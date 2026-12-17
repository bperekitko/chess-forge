export const resourceTypes = {
  platform: "Training platform",
  book: "Book",
  course: "Course",
  material: "Personal material",
  position: "Training position",
  tool: "Local tool",
  video: "Video",
} as const;

export const accessModels = {
  free: "Free",
  partial: "Partially free",
  paid: "Paid",
} as const;

export const availabilityLabels = {
  available: "Available",
  unavailable: "Unavailable",
  unknown: "Availability unknown",
} as const;

export const accessStatuses = {
  has_access: "Has access",
  owned: "Owned",
  no_access: "No access",
  unknown: "Access not recorded",
} as const;

export interface ResourceInput {
  name: string;
  description: string | null;
  resource_type: keyof typeof resourceTypes;
  category: string | null;
  competency_labels: string[];
  recommended_level: string | null;
  difficulty: string | null;
  url: string | null;
  reference: string | null;
  access_model: keyof typeof accessModels | null;
  availability: keyof typeof availabilityLabels;
  access_status: keyof typeof accessStatuses;
}

export interface Resource extends ResourceInput {
  id: string;
  origin: "built_in" | "user_defined";
  archived: boolean;
}

export function effectiveAvailability(resource: Resource) {
  return resource.access_status === "no_access"
    ? "unavailable"
    : resource.availability;
}

export class ResourceError extends Error {
  constructor(public readonly field?: string) {
    super("Unable to save the resource.");
  }
}

async function request(path: string, options: RequestInit) {
  const response = await fetch(`/api/resources${path}`, {
    ...options,
    signal: options.signal
      ? AbortSignal.any([options.signal, AbortSignal.timeout(6000)])
      : AbortSignal.timeout(6000),
    cache: "no-store",
  });
  if (!response.ok) {
    if (response.status === 422) {
      const problem: { detail?: { loc?: string[] }[] } = await response.json();
      throw new ResourceError(problem.detail?.[0]?.loc?.[1]);
    }
    throw new ResourceError();
  }
  return response;
}

export async function listResources(archived: boolean, signal: AbortSignal) {
  const response = await request(archived ? "?archived=true" : "", { signal });
  return (await response.json()) as Resource[];
}

export async function saveResource(input: ResourceInput, id?: string) {
  const response = await request(id ? `/${id}` : "", {
    method: id ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  return (await response.json()) as Resource;
}

export async function archiveResource(id: string) {
  await request(`/${id}/archive`, { method: "POST" });
}
