// The whole page. Text is always added with textContent (never innerHTML),
// so nothing a player types can run as code.

const app = document.querySelector("#app");
const statusLine = document.querySelector("#status");
const KEY = "phishing-tutor-session";

let sessionId = null;
let emails = [];
let answered = {}; // email id -> feedback from the server

// ---------- small helpers ----------

/** Makes an element: el("p", { class: "muted" }, "Hello") */
function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((child) => child != null && child !== false));
  return node;
}

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const response = await fetch(`/api/sessions${path}`, options);
  if (!response.ok) {
    const error = new Error(`Request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

/** Remembers the session so a refresh keeps your place. Private windows may block it. */
const memory = {
  get() { try { return sessionStorage.getItem(KEY); } catch { return null; } },
  set(id) { try { id ? sessionStorage.setItem(KEY, id) : sessionStorage.removeItem(KEY); } catch { /* fine */ } },
};

/** Swaps the screen and moves focus to its heading for keyboard and screen reader users. */
function show(stage, ...nodes) {
  for (const step of document.querySelectorAll(".steps li")) {
    if (step.dataset.step === stage) step.setAttribute("aria-current", "step");
    else step.removeAttribute("aria-current");
  }
  statusLine.textContent = "";
  app.replaceChildren(...nodes);
  const heading = app.querySelector("[data-focus]") ?? app;
  heading.focus({ preventScroll: true });
}

/** Runs a button's action, blocks double clicks, and explains any failure. */
async function run(button, busyText, action) {
  const label = button.textContent;
  button.disabled = true;
  button.textContent = busyText;
  statusLine.textContent = "";
  try {
    await action();
  } catch (error) {
    if (error.status === 409) return resume(); // out of step, for example in a second tab
    statusLine.textContent = "That didn't go through. Check your connection and try again.";
  } finally {
    button.disabled = false;
    button.textContent = label;
  }
}

// ---------- screens ----------

function startScreen() {
  const begin = el("button", {
    class: "button", type: "button",
    onclick: () => run(begin, "Starting…", async () => {
      const session = await api("", {});
      sessionId = session.session_id;
      answered = {};
      memory.set(sessionId);
      await quizScreen("pre");
    }),
  }, "Start the first quiz");

  show(null, el("div", { class: "narrow" },
    el("h1", { tabindex: "-1", "data-focus": true }, "Can you tell which emails are fake?"),
    el("p", {}, "Read 10 emails, decide which are phishing, and explain why. You'll get feedback on your reasoning."),
    el("div", { class: "card" },
      el("ul", { class: "list" },
        el("li", {}, "A 5-question quiz before and after shows what you learned."),
        el("li", {}, "Every company, person and link is made up."),
        el("li", {}, "Your answers are saved without your name and may be sent to Google's Gemini AI for feedback. Google may use them to improve its products. Please don't type personal details."))),
    begin));
}

async function quizScreen(phase) {
  const questions = await api(`/${sessionId}/quiz/${phase}`);
  const submit = el("button", { class: "button", type: "submit" }, "Submit quiz");
  const form = el("form", { class: "narrow" },
    el("h1", { tabindex: "-1", "data-focus": true }, phase === "pre" ? "First quiz" : "Second quiz"),
    el("p", { class: "muted" }, phase === "pre"
      ? "Answer as well as you can. You'll see the right answers at the end."
      : "Five new questions. Then you'll see how you did on both quizzes."),
    questions.map((q, i) => el("fieldset", { class: "card" },
      el("legend", {}, `${i + 1}. ${q.question}`),
      q.options.map((option, j) => el("label", { class: "option" },
        el("input", { type: "radio", name: `q${i}`, value: j, required: true }), el("span", {}, option))))),
    submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const data = new FormData(form);
    const answers = questions.map((_, i) => Number(data.get(`q${i}`)));
    run(submit, "Saving…", async () => {
      await api(`/${sessionId}/quiz/${phase}`, { answers });
      if (phase === "pre") await inboxScreen();
      else await resultsScreen();
    });
  });
  show(phase, form);
  scrollTo(0, 0);
}

async function inboxScreen(emailId) {
  if (!emails.length) emails = await api(`/${sessionId}/emails`);
  const email = emails.find((e) => e.id === emailId) ?? emails.find((e) => !answered[e.id]) ?? emails[0];
  const count = Object.keys(answered).length;

  const list = el("nav", { class: "card inbox", "aria-label": "Inbox" },
    el("h2", {}, `Inbox: ${count} of ${emails.length} answered`),
    el("ol", {}, emails.map((e) => {
      const result = answered[e.id];
      return el("li", {}, el("button", {
        class: "row", type: "button", "aria-current": e.id === email.id ? "true" : null,
        onclick: () => inboxScreen(e.id),
      },
        el("span", { class: "who" }, e.from_name),
        el("span", { class: "subject" }, e.subject),
        result && el("span", { class: `result ${result.is_correct ? "good-text" : "bad-text"}` },
          result.is_correct ? "✓ Correct" : "✗ Missed")));
    })));

  const message = el("article", { class: "card" },
    el("h1", { tabindex: "-1", "data-focus": true }, email.subject),
    el("p", { class: "address" }, "From ", el("strong", {}, email.from_name), " ", el("code", {}, email.from_address)),
    el("p", { class: "body" }, email.body),
    email.links.map((link) => el("p", { class: "links" },
      el("strong", {}, `Link “${link.text}”`), " goes to ", el("code", {}, link.url))));

  show("emails", el("div", { class: "mail" }, list,
    el("div", { class: "pane" }, message,
      answered[email.id] ? feedbackCard(answered[email.id]) : answerForm(email))));
  const current = list.querySelector("[aria-current]");
  current.parentElement.parentElement.scrollLeft = current.offsetLeft - 16;
}

function answerForm(email) {
  const option = (value, text) => el("label", { class: "option" },
    el("input", { type: "radio", name: "verdict", value, required: true }), el("span", {}, text));
  const submit = el("button", { class: "button", type: "submit" }, "Check my answer");
  const form = el("form", { class: "card answer" },
    el("fieldset", {}, el("legend", {}, "Is this email phishing or real?"),
      el("div", { class: "choices" }, option("phishing", "Phishing"), option("real", "Real"))),
    el("div", {},
      el("label", { for: "why" }, "What makes you think so?"),
      el("textarea", { id: "why", name: "why", maxlength: 600, required: true })),
    submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const data = new FormData(form);
    run(submit, "Reading your answer…", async () => {
      answered[email.id] = await api(`/${sessionId}/emails/${email.id}`, {
        said_phishing: data.get("verdict") === "phishing",
        explanation: data.get("why"),
      });
      await inboxScreen(email.id);
      const heading = document.querySelector("#feedback-title");
      heading.focus({ preventScroll: true });
      heading.parentElement.scrollIntoView({ block: "nearest" });
    });
  });
  return form;
}

function feedbackCard(result) {
  const finished = emails.every((e) => answered[e.id]);
  const next = el("button", {
    class: "button", type: "button",
    onclick: () => run(next, "Loading…", async () => {
      if (finished) return quizScreen("post");
      await inboxScreen();
      scrollTo(0, 0);
    }),
  }, finished ? "Take the second quiz" : "Next email");
  return el("section", { class: `card feedback ${result.is_correct ? "good" : "bad"}`, "aria-labelledby": "feedback-title" },
    el("h2", { id: "feedback-title", tabindex: "-1" },
      `${result.is_correct ? "Correct" : "Not quite"}: this email is ${result.is_phishing ? "phishing" : "real"}`),
    el("p", {}, result.feedback),
    el("div", {}, el("h3", {}, "Clues in this email"),
      el("ul", { class: "list" }, result.clues.map((clue) => el("li", {}, clue.text,
        clue.found && el("strong", { class: "good-text" }, " You noticed this."))))),
    result.explanation && el("p", { class: "quote small" }, `You wrote: “${result.explanation}”`),
    el("p", { class: "muted small" }, result.source === "ai"
      ? "Feedback written by AI, checked against a fixed list of clues. It can still make mistakes."
      : "Basic feedback from word matching. It may miss clues you described in other words."),
    next);
}

async function resultsScreen() {
  const r = await api(`/${sessionId}/results`);
  const score = (label, value) => el("div", { class: "card score" }, el("strong", {}, value), label);
  const mark = (right) => el("td", { class: right ? "good-text" : "bad-text" }, right ? "✓ Right" : "✗ Wrong");
  const change = r.post_score - r.pre_score;
  const headline = change > 0 ? `You got ${change} more right on the second quiz`
    : r.post_score === r.quiz_total ? "You got everything right on the second quiz"
    : change === 0 ? "Your quiz score stayed the same" : "The second quiz was tougher for you";

  show("done", el("div", { class: "narrow" },
    el("h1", { tabindex: "-1", "data-focus": true }, headline),
    el("div", { class: "scores" },
      score("First quiz", `${r.pre_score} / ${r.quiz_total}`),
      score("Emails", `${r.email_score} / ${r.email_total}`),
      score("Second quiz", `${r.post_score} / ${r.quiz_total}`)),
    el("div", { class: "card" }, el("table", {},
      el("thead", {}, el("tr", {}, ["Skill", "First", "Second"].map((t) => el("th", { scope: "col" }, t)))),
      el("tbody", {}, r.skills.map((s) => el("tr", {}, el("th", { scope: "row" }, s.name), mark(s.pre), mark(s.post)))))),
    r.review.length > 0 && el("div", { class: "card narrow" }, el("h2", {}, "Questions to review"),
      r.review.map((q) => el("div", {}, el("h3", {}, q.question),
        el("p", {}, `You chose: ${q.your_answer}`), el("p", { class: "good-text" }, `Right answer: ${q.right_answer}`)))),
    el("button", { class: "button", type: "button", onclick: () => { memory.set(null); startScreen(); } }, "Play again")));
  scrollTo(0, 0);
}

// ---------- start or pick up where you left off ----------

async function resume() {
  sessionId = memory.get() ?? sessionId;
  if (!sessionId) return startScreen();
  try {
    const state = await api(`/${sessionId}`);
    answered = state.answered;
    if (state.stage === "emails") await inboxScreen();
    else if (state.stage === "done") await resultsScreen();
    else await quizScreen(state.stage);
  } catch (error) {
    if (error.status === 404) memory.set(null);
    startScreen();
    if (error.status !== 404) statusLine.textContent = "We couldn't load your saved game. Refresh to try again.";
  }
}

resume();
