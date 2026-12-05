import { useEffect, useRef, useState } from "react";
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  StatusIndicator,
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
    icon: "training",
    description: "Build and practice your opening repertoire.",
  },
  calculation: {
    icon: "target",
    description: "Train visualization and decision-making.",
  },
  patterns: {
    icon: "puzzle",
    description: "Recognize common motifs and recurring ideas.",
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
        <span
          className="library-category-visual"
          data-art={design ? key : "general"}
          aria-hidden="true"
        />
        <span className="library-category-body">
          <span className="library-category-title">
            <Icon name={design?.icon ?? "book"} />
            {category}
          </span>
          {design && (
            <span className="library-category-description">
              {design.description}
            </span>
          )}
          <span className="library-category-count">
            <Icon name="library" />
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
      <Card>
        <div className="library-resource-header">
          <div>
            <h2>{name}</h2>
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
          <StatusIndicator
            tone={
              availability === "unavailable"
                ? "error"
                : availability === "available"
                  ? "success"
                  : "warning"
            }
          >
            {availabilityLabels[availability]}
          </StatusIndicator>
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
                <Button aria-label={`Edit ${name}`} onClick={onEdit}>
                  Edit
                </Button>
                <Button aria-label={`Archive ${name}`} onClick={onArchive}>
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
  const focusToolbar = useRef(false);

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
    if (!archiving && editor === undefined && focusToolbar.current) {
      focusToolbar.current = false;
      addButton.current?.focus();
    }
  }, [archiving, editor]);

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
    focusToolbar.current = true;
    setEditor(undefined);
  }

  function onSaved(resource: Resource) {
    setResources((current) => [
      ...(current ?? []).filter(({ id }) => id !== resource.id),
      resource,
    ]);
    setBrowseResources(true);
    setNotice(`${resource.name} saved.`);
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
      focusToolbar.current = true;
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
        <Button
          className="button button-primary"
          onClick={() => {
            setNotice("");
            setEditor(null);
          }}
          ref={addButton}
          disabled={
            !resources || archived || editor !== undefined || Boolean(archiving)
          }
        >
          Add Resource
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
      {notice && <p role="status">{notice}</p>}
      {editor !== undefined && (
        <ResourceEditor
          key={editor?.id ?? "new"}
          resource={editor}
          onSave={onSaved}
          onCancel={closeEditor}
        />
      )}
      {archiving && (
        <Card>
          <h2
            className="configuration-heading"
            ref={archiveHeading}
            tabIndex={-1}
          >
            Archive {archiving.name}?
          </h2>
          <p>
            Archived resources are hidden from the active library. Their records
            are kept.
          </p>
          <div className="configuration-actions">
            <Button
              className="button button-primary"
              disabled={archiveBusy}
              onClick={() => void confirmArchive(archiving)}
            >
              {archiveBusy ? "Archiving…" : "Confirm archive"}
            </Button>
            <Button
              disabled={archiveBusy}
              onClick={() => {
                focusToolbar.current = true;
                setArchiving(undefined);
                setArchiveError(false);
              }}
            >
              Cancel
            </Button>
          </div>
          {archiveError && (
            <p role="alert" className="field-error">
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
          <fieldset className="library-filters">
            <legend className="sr-only">Filter training resources</legend>
            <label className="library-field library-search">
              <span className="sr-only">Search by name</span>
              <Icon name="search" />
              <input
                ref={searchInput}
                placeholder="Search in library…"
                type="search"
                maxLength={120}
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </label>
            <label className="library-field library-category-filter">
              <span className="sr-only">Training category</span>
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
                    setEditor(resource);
                  }}
                  onArchive={() => {
                    setNotice("");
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
