import { useEffect, useRef, useState } from "react";

const muteKey = "chessforge:timer-muted";

function read(key: string) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Sound and in-memory deduplication remain available.
  }
}

export function useTimerSound(sessionId: string) {
  const audio = useRef<AudioContext>(null);
  const signaled = useRef(new Set<string>());
  const [enabled, setEnabled] = useState(false);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(
    () => () => {
      if (audio.current) void audio.current.close().catch(() => undefined);
    },
    [],
  );

  return {
    label: enabled ? "Mute timer sound" : "Enable timer sound",
    unavailable,
    async toggle() {
      if (enabled) {
        write(muteKey, "yes");
        setEnabled(false);
        return;
      }
      try {
        const context = (audio.current ??= new AudioContext());
        await context.resume();
        write(muteKey, "no");
        setEnabled(context.state === "running");
        setUnavailable(context.state !== "running");
      } catch {
        setUnavailable(true);
      }
    },
    signal(exerciseId: string, durationRevision: number) {
      const key = `chessforge:timer:${sessionId}:${exerciseId}:${durationRevision}`;
      const context = audio.current;
      if (!enabled || read(muteKey) === "yes" || context?.state !== "running")
        return;
      function play() {
        if (
          !context ||
          signaled.current.has(key) ||
          read(key) === "played" ||
          read(muteKey) === "yes"
        )
          return;
        signaled.current.add(key);
        write(key, "played");
        const oscillator = context.createOscillator();
        const volume = context.createGain();
        oscillator.frequency.value = 660;
        volume.gain.setValueAtTime(0.12, context.currentTime);
        volume.gain.exponentialRampToValueAtTime(
          0.001,
          context.currentTime + 0.35,
        );
        oscillator.connect(volume);
        volume.connect(context.destination);
        oscillator.start();
        oscillator.stop(context.currentTime + 0.35);
      }
      if (navigator.locks)
        void navigator.locks
          .request(key, play)
          .catch(() => setUnavailable(true));
      else {
        try {
          play();
        } catch {
          setUnavailable(true);
        }
      }
    },
  };
}
