import { useEffect, useRef, useState } from "react";

const formats = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];
const maximumRecordingMs = 25_000;
const endOfSpeechMs = 2000;

function release(session) {
  if (!session) return;
  clearTimeout(session.limit);
  clearInterval(session.detector);
  if (session.recorder && session.recorder.state !== "inactive") session.recorder.stop();
  session.stream?.getTracks().forEach(track => track.stop());
  if (session.audio && session.audio.state !== "closed") {
    void session.audio.close().catch(() => {});
  }
}

function stopAfterPause(session) {
  if (!session.audio) return;
  const source = session.audio.createMediaStreamSource(session.stream);
  const analyser = session.audio.createAnalyser();
  source.connect(analyser);
  const samples = new Float32Array(analyser.fftSize);
  let lastSpeech = 0;
  session.detector = setInterval(() => {
    analyser.getFloatTimeDomainData(samples);
    const level = Math.sqrt(samples.reduce((sum, sample) => sum + sample * sample, 0) / samples.length);
    const now = performance.now();
    if (level > 0.018) lastSpeech = now;
    if (lastSpeech && now - lastSpeech >= endOfSpeechMs && session.recorder.state === "recording") {
      session.recorder.stop();
    }
  }, 80);
}

export default function useVoiceRecorder({ onRecorded, onError }) {
  const [status, setStatus] = useState("");
  const current = useRef(null);
  const format = typeof MediaRecorder !== "undefined"
    && formats.find(type => MediaRecorder.isTypeSupported(type));
  const available = Boolean(format && navigator.mediaDevices?.getUserMedia);

  useEffect(() => () => {
    const session = current.current;
    current.current = null;
    release(session);
  }, []);

  function cancel() {
    const session = current.current;
    current.current = null;
    release(session);
    setStatus("");
  }

  async function toggle() {
    if (current.current) {
      const { recorder } = current.current;
      if (recorder?.state === "recording") recorder.stop();
      return;
    }
    if (!available) return;

    const session = {};
    current.current = session;
    setStatus("opening");
    try {
      // Create the audio context during the button gesture so pause detection can run.
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (AudioContext) {
        try {
          session.audio = new AudioContext();
          void session.audio.resume().catch(() => {});
        } catch {
          // The stop button still works if audio analysis is unavailable.
        }
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (current.current !== session) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      session.stream = stream;
      const recorder = new MediaRecorder(stream, { mimeType: format, audioBitsPerSecond: 48_000 });
      session.recorder = recorder;
      const chunks = [];
      recorder.ondataavailable = event => {
        if (event.data.size) chunks.push(event.data);
      };
      recorder.onstop = () => {
        if (current.current !== session) return;
        cancel();
        const recording = new Blob(chunks, { type: (recorder.mimeType || format).split(";", 1)[0] });
        if (recording.size) onRecorded(recording);
        else onError("No audio was recorded. Try speaking again.");
      };
      recorder.onerror = () => {
        if (current.current !== session) return;
        cancel();
        onError("The recording stopped unexpectedly. Try again.");
      };

      recorder.start();
      setStatus("recording");
      session.limit = setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, maximumRecordingMs);
      try {
        stopAfterPause(session);
      } catch {
        // Keep manual stop available if pause detection could not start.
      }
    } catch (error) {
      if (current.current !== session) return;
      cancel();
      onError(error.name === "NotAllowedError"
        ? "Allow microphone access in your browser to use voice chat."
        : "Couldn't start the microphone. Check that one is connected and try again.");
    }
  }

  return { available, status, toggle, cancel };
}
