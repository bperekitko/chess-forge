import {
  Button,
  ErrorState,
  LoadingState,
  StatusIndicator,
} from "../ui/components";
import { messages } from "./messages";
import { useBackendHealth } from "./useBackendHealth";

export function BackendStatus() {
  const { status, retry } = useBackendHealth();
  const unavailable = status === "unavailable";
  return (
    <div className="backend-status">
      <div role="status" aria-atomic="true">
        {status === "checking" && <LoadingState label={messages.checking} />}
        {status === "connected" && (
          <StatusIndicator tone="success">{messages.connected}</StatusIndicator>
        )}
        {unavailable && <ErrorState label={messages.unavailable} />}
      </div>
      {unavailable && <Button onClick={retry}>{messages.retry}</Button>}
    </div>
  );
}
