import React, { useEffect, useRef, useState } from "react";
import Icon from "./Icon.jsx";
import { apiRequest } from "./api.js";
import useVoiceRecorder from "./useVoiceRecorder.js";
import "./chat.css";

const messageLimit = 2000;
const contextMessageLimit = 13;

function numbered(steps) {
  return steps.map((step, index) => `${index + 1}. ${step}`).join("\n");
}

export default function Chat({ token, onSessionExpired, onSaved }) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [action, setAction] = useState(null);
  const [saving, setSaving] = useState(false);
  const [voicePending, setVoicePending] = useState(false);
  const [voiceReplies, setVoiceReplies] = useState(true);
  const openNow = useRef(false);
  const voiceEnabled = useRef(true);
  const spokenAction = useRef(false);
  const launcher = useRef(null);
  const input = useRef(null);
  const transcript = useRef(null);
  const request = useRef(null);

  const voice = useVoiceRecorder({ onRecorded: recording => sendTurn({ recording }), onError: setError });
  const speech = window.speechSynthesis;
  const listening = voice.status === "recording";
  const composerLocked = Boolean(pending || action || voice.status || voicePending);

  useEffect(() => () => {
    request.current?.abort();
    speech?.cancel();
  }, [speech]);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  useEffect(() => {
    const log = transcript.current;
    if (open && log) log.scrollTop = log.scrollHeight;
  }, [open, messages, pending, error, action, saving, voice.status, voicePending]);

  function close() {
    openNow.current = false;
    voice.cancel();
    speech?.cancel();
    setOpen(false);
    launcher.current?.focus();
  }

  function speak(text) {
    if (!speech || !voiceEnabled.current || !openNow.current) return;
    speech.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    const voices = speech.getVoices();
    const englishVoice = voices.find(voice => voice.lang.toLowerCase() === "en-in")
      || voices.find(voice => /^en(?:-|$)/i.test(voice.lang));
    if (englishVoice) utterance.voice = englishVoice;
    utterance.lang = englishVoice?.lang || "en-IN";
    speech.speak(utterance);
  }

  function toggleVoiceReplies() {
    voiceEnabled.current = !voiceEnabled.current;
    setVoiceReplies(voiceEnabled.current);
    if (!voiceEnabled.current) speech?.cancel();
  }

  function toggleMicrophone() {
    if (!listening) {
      speech?.cancel();
      setError("");
    }
    void voice.toggle();
  }

  function send(event) {
    event.preventDefault();
    if (!composerLocked) void sendTurn({ typed: draft });
  }

  async function sendTurn({ typed, recording }) {
    let text = typed?.trim() || "";
    if ((!text && !recording) || action || request.current) return;

    const controller = new AbortController();
    request.current = controller;
    if (!recording) setDraft("");
    setError("");
    try {
      if (recording) {
        setVoicePending(true);
        const result = await apiRequest("chat/transcribe", {
          method: "POST", token, signal: controller.signal, body: recording
        });
        text = result.text.trim();
        setVoicePending(false);
      }
      setPending(text);
      const nextMessages = [...messages, { role: "user", text }];
      const { reply, action: proposal } = await apiRequest("chat", {
        method: "POST",
        token,
        signal: controller.signal,
        body: { messages: nextMessages.slice(-contextMessageLimit).map(message => ({
          ...message,
          text: message.text.slice(0, 16000)
        })) }
      });
      const answer = proposal ? `${reply}\n${numbered(proposal.previews)}` : reply;
      setMessages([...nextMessages, { role: "assistant", text: answer }]);
      setAction(proposal || null);
      spokenAction.current = Boolean(proposal && recording);
      if (recording) speak(answer);
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error.status === 401) {
        onSessionExpired();
        return;
      }
      setError(error.message);
      setDraft(current => current || text);
    } finally {
      request.current = null;
      if (!controller.signal.aborted) {
        setPending("");
        setVoicePending(false);
      }
    }
  }

  function finishAction(text) {
    setMessages(current => [
      ...current.slice(0, -1),
      { role: "assistant", text: `${current.at(-1).text}\n${text}` }
    ]);
    setAction(null);
    if (spokenAction.current) {
      speak(text);
      spokenAction.current = false;
    }
  }

  async function saveAction() {
    if (!action || request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setSaving(true);
    setError("");
    try {
      const { receipts } = await apiRequest("chat/confirm", {
        method: "POST", token, body: action.plan, signal: controller.signal
      });
      const title = receipts.length === 1 ? "Saved." : `Saved all ${receipts.length} changes.`;
      finishAction(`${title}\n${numbered(receipts)}`);
      onSaved();
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error.status === 401) {
        onSessionExpired();
        return;
      }
      if (!error.status || error.status >= 500) {
        finishAction("Save status unknown. Check your ledger before submitting the changes again.");
        onSaved();
      } else {
        finishAction(`Nothing was saved. ${error.message}`);
      }
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setSaving(false);
    }
  }

  return (
    <aside className="ledger-chat" aria-label="AI chat"
      onKeyDown={event => {
        if (open && event.key === "Escape") close();
      }}>
      <section id="ledger-chat-panel" className="ledger-chat-panel" aria-labelledby="ledger-chat-title" hidden={!open}>
        <header className="ledger-chat-header">
          <Icon name="chat" />
          <h2 id="ledger-chat-title">Ledger assistant</h2>
          {speech && voice.available && (
            <button className="ledger-chat-close" type="button" onClick={toggleVoiceReplies}
              aria-label="Spoken replies" aria-pressed={voiceReplies}
              title={voiceReplies ? "Mute spoken replies" : "Enable spoken replies"}>
              <Icon name={voiceReplies ? "speaker" : "speaker-off"} />
            </button>
          )}
          <button className="ledger-chat-close" type="button" onClick={close} aria-label="Close AI chat">
            <Icon name="close" />
          </button>
        </header>
        <div className="ledger-chat-log" ref={transcript} role="log" aria-label="Conversation" tabIndex={0}>
          {!messages.length && !pending && (
            <p className="ledger-chat-intro">Ask about your books, balances, or transactions. You can prepare several changes in one message.</p>
          )}
          {messages.map(({ role, text }, index) => (
            <p className={`ledger-chat-message ledger-chat-${role}`} key={index}>
              <span className="sr-only">{role === "user" ? "You: " : "Assistant: "}</span>{text}
            </p>
          ))}
          {pending && (
            <>
              <p className="ledger-chat-message ledger-chat-user"><span className="sr-only">You: </span>{pending}</p>
              <p className="ledger-chat-status">Waiting for Gemini…</p>
            </>
          )}
          {action && (
            <div className="ledger-chat-confirm" role="group" aria-label="Review ledger changes">
              <button type="button" onClick={saveAction} disabled={saving}>
                {saving ? "Saving…" : "Confirm and save"}
              </button>
              <button type="button" className="button-secondary" disabled={saving}
                onClick={() => finishAction("Cancelled.")}>Cancel</button>
            </div>
          )}
          {voice.status && (
            <p className="ledger-chat-status" role="status">
              {listening ? "Listening. Pause when finished or tap the microphone to send." : "Opening microphone..."}
            </p>
          )}
          {voicePending && <p className="ledger-chat-status" role="status">Transcribing your message...</p>}
          {error && <p className="ledger-chat-error" role="alert">{error}</p>}
        </div>
        <form className="ledger-chat-form" onSubmit={send}>
          <label className="sr-only" htmlFor="ledger-chat-input">Your message</label>
          <input id="ledger-chat-input" ref={input} value={draft} maxLength={messageLimit} readOnly={composerLocked}
            placeholder="Type a question…" autoComplete="off" onChange={event => setDraft(event.target.value)} />
          {voice.available && (
            <button className="ledger-chat-mic button-secondary" type="button" onClick={toggleMicrophone}
              disabled={Boolean(pending || action || voicePending || voice.status === "opening")}
              aria-label={listening ? "Stop recording and send" : "Record a voice message"}
              aria-pressed={listening} title={listening ? "Stop recording and send" : "Record a voice message"}>
              <Icon name={listening ? "stop" : "mic"} />
            </button>
          )}
          <button type="submit" disabled={composerLocked || !draft.trim()} aria-label="Send message">
            <Icon name="next" />
          </button>
        </form>
      </section>
      <button className="ledger-chat-launcher" type="button" ref={launcher}
        aria-controls="ledger-chat-panel" aria-expanded={open} onClick={open ? close : () => {
          openNow.current = true;
          setOpen(true);
        }}>
        <Icon name="chat" /> Ask AI
      </button>
    </aside>
  );
}
