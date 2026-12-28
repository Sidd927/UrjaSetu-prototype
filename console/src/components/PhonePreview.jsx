import { useEffect, useState } from "react";
import { fmtWhen, homeName } from "../lib/derive.js";
import Tag from "./Tag.jsx";

const LANGUAGE_NAMES = { en: "English", hi: "हिन्दी", mr: "मराठी" };
const LANGUAGE_IN_ENGLISH = { en: "English", hi: "Hindi", mr: "Marathi" };
const KIND_NAMES = {
  event_call: "Voice call",
  event_sms: "SMS",
  credit_sms: "SMS, after the hour",
  shed_advice_sms: "SMS, during a cut",
};
const KEY_NAMES = { join: "joins", skip: "skips", no_answer: "does not answer" };

// The home to show: the one picked in the mimic or table, else the first home called this hour.
export function previewHome(hour, selected) {
  return selected ?? hour.homes.find((h) => h.selected)?.id ?? null;
}

// A reply pressed on this mock is simulated; only one from a live call is real. Without either, the run assumed an
// answer, and says so: a home counts only once it presses 1.
export function replyNote(reply, joinRate) {
  if (!reply) return "No reply yet. The keys below simulate a keypress.";
  if (reply.source === "assumed") {
    const rate = joinRate == null ? "" : ` The run assumes ${Math.round(joinRate * 100)}% of called homes press 1, a share nobody has measured.`;
    const what = reply.choice === "join"
      ? "No key pressed yet. The run assumes this home presses 1, so it counts."
      : "No key pressed yet. The run assumes this home does not answer, so it is not counted and gets no credit.";
    return `${what}${rate} The keys below simulate a keypress.`;
  }
  if (reply.source === "real") return `Real reply from a live call: ${KEY_NAMES[reply.choice]}.`;
  return `Simulated reply: ${KEY_NAMES[reply.choice]}.${reply.choice === "skip" ? " Dispatch was rerun without this home." : ""}`;
}

export default function PhonePreview({ hour, selected, runVersion, onReplied }) {
  const home = previewHome(hour, selected);
  const [body, setBody] = useState(null);
  const [language, setLanguage] = useState(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState(null);

  useEffect(() => {
    if (!home) return undefined;
    let live = true;
    fetch(`/api/notifications?household_id=${encodeURIComponent(home)}`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => live && setBody(data))
      .catch(() => live && setBody(null));
    return () => {
      live = false;
    };
  }, [home, runVersion]);

  const press = (m, choice) => {
    setBusy(true);
    setFailure(null);
    fetch("/api/notify/replies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ household_id: m.household_id, event_at: m.event_at, choice }),
    })
      .then((res) => {
        if (!res.ok) throw new Error(`The API answered ${res.status}.`);
        return onReplied(m.household_id);
      })
      .catch((err) => setFailure(err.message))
      .finally(() => setBusy(false));
  };

  if (!home || !body) return null;
  const messages = body.messages;
  const shown = language ?? messages[0]?.language ?? "en";

  return (
    <section id="phone" className="panel" aria-labelledby="phone-title">
      <header className="panel-head">
        <div>
          <h2 id="phone-title">What {homeName(home)} would hear and read</h2>
          <p className="note">No app needed: a voice call half an hour before each hour the home is called, a text to back it up, and advice by text if a cut runs its battery low. Calls and texts go out only between 8 am and 9 pm, so no hour is planned that cannot be announced; advice in a cut may go out from 6 am to 11 pm. Nothing is sent from here: a live call goes only from a script, to someone who agreed.{messages[0] && ` This home is assumed to prefer ${LANGUAGE_IN_ENGLISH[messages[0].language]}.`}</p>
        </div>
        <div className="segments" role="group" aria-label="Choose language">
          {body.languages.map((key) => (
            <button key={key} type="button" className="segment" aria-pressed={shown === key} onClick={() => setLanguage(key)} lang={key}>{LANGUAGE_NAMES[key]}</button>
          ))}
        </div>
      </header>
      {messages.length === 0 ? (
        <p className="note">This home gets no messages in these three days: it is never called and never runs low in a cut.</p>
      ) : (
        <ol className="phone">
          {messages.map((m) => (
            <li key={`${m.kind}-${m.send_at}`} className={`bubble bubble-${m.channel}`}>
              <div className="bubble-head">
                <strong>{KIND_NAMES[m.kind]}</strong>
                <span>{fmtWhen(m.send_at)}</span>
              </div>
              <p lang={shown}>{m.texts[shown]}</p>
              {m.channel === "ivr" && (
                <>
                  <p className="note small">{replyNote(m.reply, body.assumed_join_rate)}</p>
                  <div className="keypad" role="group" aria-label="Simulate a keypress">
                    {Object.entries(m.keys).map(([key, action]) => (
                      <button key={key} type="button" className="button" disabled={busy} aria-pressed={m.reply?.choice === action} onClick={() => press(m, action)}>
                        Press {key}: {action}
                      </button>
                    ))}
                  </div>
                </>
              )}
              {m.sms_segments && <p className="note small">{m.sms_segments[shown]} SMS {m.sms_segments[shown] === 1 ? "part" : "parts"}</p>}
            </li>
          ))}
        </ol>
      )}
      {busy && <p className="note" role="status">Rerunning dispatch with this reply. With real data this takes about 15 seconds.</p>}
      {failure && <p className="note" role="alert">The reply was not recorded: {failure}</p>}
      <div className="tags">
        <span>Messages <Tag kind="simulated" /></span>
        <span>Keys pressed here <Tag kind="simulated" /></span>
        <span>Hindi and Marathi wording <Tag kind="assumption" /></span>
      </div>
    </section>
  );
}
