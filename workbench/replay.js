"use strict";
const byId = (id) => document.getElementById(id);
const bundle = JSON.parse(byId("recording").textContent);
const entries = Object.entries(bundle.policies);
const policy = byId("policy");
const scenario = byId("scenario");
const timeline = byId("timeline");
const detail = byId("detail");

function add(parent, tag, text) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    parent.append(node);
    return node;
}
function showTurn(turn, selected) {
    for (const button of timeline.querySelectorAll("button")) {
        button.setAttribute("aria-pressed", String(button === selected));
    }
    detail.replaceChildren();
    add(detail, "h3", "Question");
    add(detail, "p", turn.question);
    add(detail, "h3", "Candidate answer");
    add(detail, "pre", turn.answer);
    add(detail, "p", "Assessment: " + turn.status);
    if (["sequence", "contrast"].includes(turn.stage)) {
        add(detail, "p", "Independent expected outcome: " + JSON.stringify(turn.oracle_expected));
    }
    add(detail, "h3", "Evidence");
    const refs = add(detail, "ul");
    for (const ref of turn.evidence) {
        const value = ref.type === "code" ? ref.path + " " + ref.start_line + "–" + ref.end_line :
            ref.type === "answer" ? "Turn " + ref.turn + " · " + ref.quote : ref.commit || ref.type;
        add(refs, "li", value);
    }
    if (!refs.children.length) add(detail, "p", "No evidence recorded.");
}
function showFrontier(trial) {
    const holder = byId("frontier");
    holder.replaceChildren();
    const atoms = trial.frontier_after_first_policy?.atoms || [];
    if (!atoms.length) add(holder, "p", "No frontier was recorded for this replay.");
    for (const atom of atoms) {
        const section = add(holder, "details");
        add(section, "summary", atom.source.path + " · " + atom.active_hypotheses.length + " active hypotheses");
        add(section, "p", "Active: " + atom.active_hypotheses.join(", "));
        if (atom.eliminated_hypotheses.length) add(section, "p", "Eliminated: " + atom.eliminated_hypotheses.join(", "));
        const table = add(section, "table");
        const header = add(add(table, "thead"), "tr");
        for (const column of ["Events", "Predictions"]) add(header, "th", column).scope = "col";
        const rows = add(table, "tbody");
        for (const row of atom.matrix) {
            const tr = add(rows, "tr");
            add(tr, "td", JSON.stringify(row.events));
            add(tr, "td", row.predictions.map((pred) => pred.model + ": " +
                (pred.status === "known" ? JSON.stringify(pred.value) : "unknown")).join(" · "));
        }
    }
}
function showTrial() {
    const [name, trials] = entries[policy.selectedIndex];
    const trial = trials[scenario.selectedIndex];
    const info = bundle.summary[name];
    const version = bundle.revisions?.[name] || bundle.revision;
    byId("summary").textContent = info.isolated + "/" + info.targets + " target misconceptions isolated · " +
        info.observations + " concept observations / " + info.questions + " actual questions across " +
        info.profiles + " profiles · " + version.slice(0, 7);
    timeline.replaceChildren();
    detail.replaceChildren();
    showFrontier(trial);
    for (const turn of trial.turns) {
        const button = add(add(timeline, "li"), "button", turn.stage + " · " + turn.status);
        button.type = "button";
        button.setAttribute("aria-pressed", "false");
        button.addEventListener("click", () => showTurn(turn, button));
        if (turn.number === 1) showTurn(turn, button);
    }
    if (!trial.turns.length) add(detail, "p", "This replay recorded no questions.");
}
function showPolicy() {
    const previous = scenario.value;
    scenario.replaceChildren();
    for (const trial of entries[policy.selectedIndex][1]) {
        const label = trial.family + " / " + trial.profile;
        const option = add(scenario, "option", label);
        option.value = label;
    }
    if ([...scenario.options].some((option) => option.value === previous)) scenario.value = previous;
    showTrial();
}
for (const [name] of entries) add(policy, "option", name);
policy.addEventListener("change", showPolicy);
scenario.addEventListener("change", showTrial);
showPolicy();
