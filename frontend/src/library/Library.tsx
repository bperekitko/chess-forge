import { useEffect, useRef, useState } from "react";
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
} from "../ui/components";
import { Icon } from "../ui/Icon";
import { options, ResourceEditor } from "./ResourceEditor";
import {
  accessModels,
  accessStatuses,
  archiveResource,
  availabilityLabels,
  listResources,
  resourceTypes,
  type Resource,
} from "./resources";
import "./library.css";

const normalize = (value: string) => value.trim().toLowerCase();

function effectiveAvailability(resource: Resource) {
  return resource.access_status === "no_access"
    ? "unavailable"
    : resource.availability;
}

const availabilityOrder = { available: 0, unknown: 1, unavailable: 2 };

const categoryArtwork = {
  tactics: {
    icon: "target",
    description: "Find the best moves and win material.",
  },
  strategy: {
    icon: "book",
    description: "Study plans, key ideas and typical structures.",
  },
  endgames: {
    icon: "crown",
    description: "Practice essential endgame techniques.",
  },
  openings: {
    icon: "rating",
    description: "Build and practice your opening repertoire.",
  },
  calculation: {
    icon: "target",
    description: "Train visualization and decision-making.",
  },
  patterns: {
    icon: "library",
    description: "Recognize recurring motifs and ideas.",
  },
} as const;

function resourceCategory(resource: Resource) {
  return resource.category?.trim() || "Uncategorized";
}

function CategoryCard({
  category,
  count,
  select,
}: {
  category: string;
  count: number;
  select: () => void;
}) {
  const key = normalize(category);
  const design = Object.hasOwn(categoryArtwork, key)
    ? categoryArtwork[key as keyof typeof categoryArtwork]
    : undefined;
  return (
    <li>
      <button type="button" className="library-category-card" onClick={select}>
        <span className="library-category-visual" aria-hidden="true">
          <Icon name={design?.icon ?? "book"} />
        </span>
        <span className="library-category-body">
          <span className="library-category-title">{category}</span>
          {design && (
            <span className="library-category-description">
              {design.description}
            </span>
          )}
          <span className="library-category-count">
            {count} {count === 1 ? "resource" : "resources"}
            <span className="library-category-arrow" aria-hidden="true">
              ›
            </span>
          </span>
        </span>
      </button>
    </li>
  );
}

function ResourceCard({
  resource,
  onEdit,
  onArchive,
  canManage,
}: {
  resource: Resource;
  onEdit: () => void;
  onArchive: () => void;
  canManage: boolean;
}) {
  const { name, access_status: accessStatus } = resource;
  const availability = effectiveAvailability(resource);

  return (
    <li>
      <Card className="library-resource-card">
        <div className="library-resource-header">
          <div>
            <h2 id={`resource-${resource.id}`} tabIndex={-1}>
              {name}
            </h2>
            <p className="field-note">
              {[
                resourceTypes[resource.resource_type],
                resource.category,
                resource.origin === "built_in" ? "Built-in" : "Personal",
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          <span
            className="library-availability"
            data-availability={availability}
          >
            {availabilityLabels[availability]}
          </span>
        </div>
        {resource.description && <p>{resource.description}</p>}
        <dl className="library-resource-details">
          <div>
            <dt>Access model</dt>
            <dd>
              {resource.access_model
                ? accessModels[resource.access_model]
                : "Not specified"}
            </dd>
          </div>
          <div>
            <dt>Your access</dt>
            <dd>{accessStatuses[accessStatus]}</dd>
          </div>
          {resource.recommended_level && (
            <div>
              <dt>Recommended level</dt>
              <dd>{resource.recommended_level}</dd>
            </div>
          )}
          {resource.difficulty && (
            <div>
              <dt>Difficulty</dt>
              <dd>{resource.difficulty}</dd>
            </div>
          )}
          {resource.reference && (
            <div>
              <dt>Reference</dt>
              <dd>{resource.reference}</dd>
            </div>
          )}
          {resource.competency_labels.length > 0 && (
            <div>
              <dt>Competencies</dt>
              <dd>{resource.competency_labels.join(", ")}</dd>
            </div>
          )}
        </dl>
        {(resource.url || canManage) && (
          <div className="library-actions">
            {resource.url && /^https?:\/\//i.test(resource.url) && (
              <a
                className="button"
                href={resource.url}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={`Open ${name} (new tab)`}
              >
                Open resource <span aria-hidden="true">↗</span>
              </a>
            )}
            {canManage && (
              <>
                <Button
                  id={`edit-resource-${resource.id}`}
                  aria-label={`Edit ${name}`}
                  onClick={onEdit}
                >
                  Edit
                </Button>
                <Button
                  id={`archive-resource-${resource.id}`}
                  className="library-subtle"
                  aria-label={`Archive ${name}`}
                  onClick={onArchive}
                >
                  Archive
                </Button>
              </>
            )}
          </div>
        )}
      </Card>
    </li>
  );
}

export function Library() {
  const [resources, setResources] = useState<Resource[]>();
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [archived, setArchived] = useState(false);
  const [browseResources, setBrowseResources] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [category, setCategory] = useState("");
  const [availability, setAvailability] = useState("");
  const [accessModel, setAccessModel] = useState("");
  const [editor, setEditor] = useState<Resource | null>();
  const [archiving, setArchiving] = useState<Resource>();
  const [archiveBusy, setArchiveBusy] = useState(false);
  const [archiveError, setArchiveError] = useState(false);
  const [notice, setNotice] = useState("");
  const searchInput = useRef<HTMLInputElement>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const archiveHeading = useRef<HTMLHeadingElement>(null);
  const archiveLock = useRef(false);
  const returnTarget = useRef<string>(null);
  const archiveErrorMessage = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    void listResources(archived, controller.signal).then(
      (result) => {
        if (!controller.signal.aborted) setResources(result);
      },
      () => {
        if (!controller.signal.aborted) setLoadError(true);
      },
    );
    return () => controller.abort();
  }, [archived, attempt]);

  useEffect(() => {
    if (archiving) archiveHeading.current?.focus();
    else if (editor === undefined && returnTarget.current) {
      (
        document.getElementById(returnTarget.current) ??
        searchInput.current ??
        addButton.current
      )?.focus();
      returnTarget.current = null;
    }
  }, [archiving, editor]);

  useEffect(() => {
    if (archiveError) archiveErrorMessage.current?.focus();
  }, [archiveError]);

  const categories = new Map<string, { name: string; count: number }>();
  resources?.forEach((resource) => {
    const name = resourceCategory(resource);
    const key = normalize(name);
    const previous = categories.get(key);
    categories.set(key, {
      name: previous?.name ?? name,
      count: (previous?.count ?? 0) + 1,
    });
  });
  const preferredCategories = Object.keys(categoryArtwork);
  const position = (key: string) => {
    const index = preferredCategories.indexOf(key);
    return index === -1 ? preferredCategories.length : index;
  };
  const orderedCategories = [...categories.entries()].sort(
    ([firstKey, first], [secondKey, second]) =>
      position(firstKey) - position(secondKey) ||
      first.name.localeCompare(second.name),
  );
  const activeCategory = categories.has(category) ? category : "";
  const showCategories =
    !archived &&
    !browseResources &&
    !normalize(search) &&
    !type &&
    !activeCategory &&
    !availability &&
    !accessModel &&
    categories.size > 0;
  const result = resources?.filter(
    (resource) =>
      normalize(resource.name).includes(normalize(search)) &&
      (!type || resource.resource_type === type) &&
      (!activeCategory ||
        normalize(resourceCategory(resource)) === activeCategory) &&
      (!availability || effectiveAvailability(resource) === availability) &&
      (!accessModel || resource.access_model === accessModel),
  );
  result?.sort(
    (first, second) =>
      availabilityOrder[effectiveAvailability(first)] -
        availabilityOrder[effectiveAvailability(second)] ||
      first.name.localeCompare(second.name),
  );

  function closeEditor() {
    setEditor(undefined);
  }

  function onSaved(resource: Resource) {
    setResources((current) => [
      ...(current ?? []).filter(({ id }) => id !== resource.id),
      resource,
    ]);
    setBrowseResources(true);
    setNotice(`${resource.name} saved.`);
    returnTarget.current = `resource-${resource.id}`;
    closeEditor();
  }

  async function confirmArchive(resource: Resource) {
    if (archiveLock.current) return;
    archiveLock.current = true;
    setArchiveBusy(true);
    setArchiveError(false);
    try {
      await archiveResource(resource.id);
      setResources((current) =>
        current?.filter(({ id }) => id !== resource.id),
      );
      setNotice(`${resource.name} archived.`);
      returnTarget.current = "library-search";
      setArchiving(undefined);
    } catch {
      setArchiveError(true);
    } finally {
      archiveLock.current = false;
      setArchiveBusy(false);
    }
  }

  return (
    <div className="library">
      <div className="library-toolbar">
        <div className="library-actions">
          <Button
            id="library-add"
            variant="primary"
            onClick={() => {
              setNotice("");
              returnTarget.current = "library-add";
              setEditor(null);
            }}
            ref={addButton}
            disabled={
              !resources ||
              archived ||
              editor !== undefined ||
              Boolean(archiving)
            }
          >
            <span aria-hidden="true">+</span> Add Resource
          </Button>
          <Button
            disabled={archived}
            onClick={() => {
              if (showCategories) {
                setBrowseResources(true);
              } else {
                setBrowseResources(false);
                setSearch("");
                setType("");
                setCategory("");
                setAvailability("");
                setAccessModel("");
                setAdvancedOpen(false);
              }
            }}
          >
            {showCategories ? "All resources" : "Browse categories"}
          </Button>
        </div>
        <label className="library-archive-toggle">
          <input
            type="checkbox"
            checked={archived}
            disabled={editor !== undefined || Boolean(archiving)}
            onChange={(event) => {
              setResources(undefined);
              setLoadError(false);
              setArchived(event.target.checked);
              setCategory("");
              setNotice("");
            }}
          />
          Show archived resources
        </label>
      </div>
      {notice && (
        <p className="library-notice" data-tone="success" role="status">
          {notice}
        </p>
      )}
      {editor !== undefined && (
        <ResourceEditor
          key={editor?.id ?? "new"}
          resource={editor}
          onSave={onSaved}
          onCancel={closeEditor}
        />
      )}
      {archiving && (
        <Card className="library-editor library-archive-confirmation">
          <h2
            className="library-editor-title"
            ref={archiveHeading}
            tabIndex={-1}
          >
            Archive {archiving.name}?
          </h2>
          <p className="field-note">
            Archived resources are hidden from the active library. Their records
            are kept.
          </p>
          <div className="library-actions">
            <Button
              variant="destructive"
              disabled={archiveBusy}
              onClick={() => void confirmArchive(archiving)}
            >
              {archiveBusy ? "Archiving…" : "Confirm archive"}
            </Button>
            <Button
              disabled={archiveBusy}
              onClick={() => {
                setArchiving(undefined);
                setArchiveError(false);
              }}
            >
              Cancel archive
            </Button>
          </div>
          {archiveError && (
            <p
              ref={archiveErrorMessage}
              tabIndex={-1}
              role="alert"
              className="library-notice"
              data-tone="error"
            >
              Unable to archive the resource. Try again.
            </p>
          )}
        </Card>
      )}
      {loadError ? (
        <Card>
          <div className="library-actions">
            <p role="alert">
              <ErrorState label="Unable to load training resources." />
            </p>
            <Button
              onClick={() => {
                setLoadError(false);
                setAttempt((value) => value + 1);
              }}
            >
              Retry
            </Button>
          </div>
        </Card>
      ) : !result ? (
        <p role="status">
          <LoadingState label="Loading training resources…" />
        </p>
      ) : (
        <>
          <fieldset className="card library-filters">
            <legend className="sr-only">Filter training resources</legend>
            <label className="library-field library-search">
              Search by name
              <input
                id="library-search"
                ref={searchInput}
                placeholder="Search in library…"
                type="search"
                maxLength={120}
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </label>
            <label className="library-field library-category-filter">
              Training category
              <select
                value={activeCategory}
                onChange={(event) => setCategory(event.target.value)}
              >
                <option value="">All Categories</option>
                {orderedCategories.map(([key, { name }]) => (
                  <option value={key} key={key}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <details
              className="library-advanced-filters"
              open={advancedOpen}
              onToggle={(event) => setAdvancedOpen(event.currentTarget.open)}
            >
              <summary>More filters</summary>
              <div className="library-advanced-controls">
                <label className="library-field">
                  Resource type
                  <select
                    value={type}
                    onChange={(event) => setType(event.target.value)}
                  >
                    <option value="">All types</option>
                    {options(resourceTypes)}
                  </select>
                </label>
                <label className="library-field">
                  Availability
                  <select
                    value={availability}
                    onChange={(event) => setAvailability(event.target.value)}
                  >
                    <option value="">Any availability</option>
                    {options(availabilityLabels)}
                  </select>
                </label>
                <label className="library-field">
                  Access model
                  <select
                    value={accessModel}
                    onChange={(event) => setAccessModel(event.target.value)}
                  >
                    <option value="">All access models</option>
                    {options(accessModels)}
                  </select>
                </label>
              </div>
            </details>
          </fieldset>
          {showCategories ? (
            <ul
              className="library-category-grid"
              role="list"
              aria-label="Training categories"
            >
              {orderedCategories.map(([key, item]) => (
                <CategoryCard
                  key={key}
                  category={item.name}
                  count={item.count}
                  select={() => {
                    setCategory(key);
                    searchInput.current?.focus();
                  }}
                />
              ))}
            </ul>
          ) : result.length ? (
            <ul
              className="library-results"
              role="list"
              aria-label={
                archived ? "Archived resources" : "Training resources"
              }
            >
              {result.map((resource) => (
                <ResourceCard
                  key={resource.id}
                  resource={resource}
                  canManage={
                    !resource.archived && editor === undefined && !archiving
                  }
                  onEdit={() => {
                    setNotice("");
                    returnTarget.current = `edit-resource-${resource.id}`;
                    setEditor(resource);
                  }}
                  onArchive={() => {
                    setNotice("");
                    returnTarget.current = `archive-resource-${resource.id}`;
                    setArchiveError(false);
                    setArchiving(resource);
                  }}
                />
              ))}
            </ul>
          ) : (
            <EmptyState
              title={
                archived ? "No archived resources match" : "No resources match"
              }
              description="Adjust the search or filters to see more resources."
            />
          )}
        </>
      )}
    </div>
  );
}
