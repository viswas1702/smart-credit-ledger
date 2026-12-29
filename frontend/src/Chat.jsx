import React, { useEffect, useRef, useState } from "react";
import Icon from "./Icon.jsx";
import { apiRequest } from "./api.js";
import "./chat.css";

const messageLimit = 2000;
const contextMessageLimit = 13;

export default function Chat({ token, onSessionExpired }) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const launcher = useRef(null);
  const input = useRef(null);
  const transcript = useRef(null);
  const request = useRef(null);

  useEffect(() => () => request.current?.abort(), []);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  useEffect(() => {
    const log = transcript.current;
    if (open && log) log.scrollTop = log.scrollHeight;
  }, [open, messages, pending, error]);

  function close() {
    setOpen(false);
    launcher.current?.focus();
  }

  async function send(event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || request.current) return;

    const nextMessages = [...messages, { role: "user", text }];
    const controller = new AbortController();
    request.current = controller;
    setDraft("");
    setError("");
    setPending(text);
    try {
      const { reply } = await apiRequest("chat", {
        method: "POST",
        token,
        signal: controller.signal,
        body: { messages: nextMessages.slice(-contextMessageLimit).map(message => ({
          ...message,
          text: message.text.slice(0, 16000)
        })) }
      });
      setMessages([...nextMessages, { role: "assistant", text: reply }]);
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error.status === 401) {
        onSessionExpired();
        return;
      }
      setError(error.message);
      setDraft(text);
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setPending("");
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
          <button className="ledger-chat-close" type="button" onClick={close} aria-label="Close AI chat">
            <Icon name="close" />
          </button>
        </header>
        <div className="ledger-chat-log" ref={transcript} role="log" aria-label="Conversation" tabIndex={0}>
          {!messages.length && !pending && (
            <p className="ledger-chat-intro">Ask a question about using Smart Credit Ledger.</p>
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
          {error && <p className="ledger-chat-error" role="alert">{error}</p>}
        </div>
        <form className="ledger-chat-form" onSubmit={send}>
          <label className="sr-only" htmlFor="ledger-chat-input">Your message</label>
          <input id="ledger-chat-input" ref={input} value={draft} maxLength={messageLimit} readOnly={Boolean(pending)}
            placeholder="Type a question…" autoComplete="off" onChange={event => setDraft(event.target.value)} />
          <button type="submit" disabled={Boolean(pending) || !draft.trim()} aria-label="Send message">
            <Icon name="next" />
          </button>
        </form>
      </section>
      <button className="ledger-chat-launcher" type="button" ref={launcher}
        aria-controls="ledger-chat-panel" aria-expanded={open} onClick={open ? close : () => setOpen(true)}>
        <Icon name="chat" /> Ask AI
      </button>
    </aside>
  );
}
