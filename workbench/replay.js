"use strict";
const byId = (id) => document.getElementById(id);
async function boot() {
    const raw = byId("recording").textContent;
    const digest = [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw)))]
        .map(value => value.toString(16).padStart(2, "0")).join("");
    if (digest !== "__REPLAY_DIGEST__") throw new Error("The recording failed its integrity check.");
    const bundle = JSON.parse(raw);
    const entries = Object.entries(bundle.policies);
    if (!entries.length) throw new Error("This recording contains no policy trials.");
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
    function showBudget(parent, budget) {
        const panel = add(parent, "details");
        panel.open = true;
        add(panel, "summary", "Evidence budget");
        add(panel, "p", budget.actual_questions_asked + " questions asked · " +
            budget.remaining_questions + " remaining before this decision");
        add(panel, "p", budget.consecutive_no_progress_turns + " consecutive turns without new evidence");
        if (budget.stopping_reason) add(panel, "p", "Stopping reason: " + budget.stopping_reason);
        for (const [label, entries] of [
            ["Covered concepts", budget.covered_concepts],
            ["Unresolved obligations", budget.unresolved_material_obligations],
            ["Reserved coverage", budget.reserved_coverage_opportunities],
        ]) {
            add(panel, "p", label + ": " + (entries?.length ? entries.join(", ") : "none recorded"));
        }
        const outcomes = add(panel, "ul");
        for (const [strategy, outcome] of budget.recent_strategy_outcomes || []) {
            add(outcomes, "li", strategy + " · " + outcome);
        }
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
        if (turn.reasoning) {
            add(detail, "h3", "Causal explanation");
            add(detail, "p", turn.reasoning.status);
            for (const item of turn.reasoning.evidence.filter(item => item.type === "answer")) {
                add(detail, "pre", item.quote);
            }
        }
        if (turn.decision?.evidence_budget) showBudget(detail, turn.decision.evidence_budget);
        if (turn.decision) {
            const panel = add(detail, "details");
            add(panel, "summary", "Strategy decision");
            add(panel, "pre", JSON.stringify(turn.decision, null, 2));
        }
        if (turn.hypothetical_proposals) {
            const panel = add(detail, "details");
            add(panel, "summary", "Alternative proposals · no answers recorded");
            add(panel, "pre", JSON.stringify(turn.hypothetical_proposals, null, 2));
        }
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
            const result = add(section, "p", "Select a recorded event sequence to inspect its oracle status.");
            result.setAttribute("aria-live", "polite");
            for (const row of atom.matrix) {
                const tr = add(rows, "tr");
                const input = add(add(tr, "td"), "button", JSON.stringify(row.events));
                input.type = "button";
                input.addEventListener("click", () => {
                    const reference = row.predictions.find(item => item.model === atom.reference_model_id);
                    result.textContent = "Recorded oracle: " + row.oracle_status + " · " +
                        (reference?.status === "known" ? "Reference outcome " + JSON.stringify(reference.value) : "Reference outcome unknown");
                });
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
            info.profiles + " profiles · Runtime " + (version ? version.slice(0, 7) : "unrecorded") +
            (trial.fixture_revision ? " · Source " + trial.fixture_revision.slice(0, 7) : "");
        if (bundle.production) {
            byId("summary").append(" · Production default: " + bundle.production);
        }
        if (Number.isFinite(info.median_preparation_seconds)) {
            byId("summary").append(" · Median preparation " + (info.median_preparation_seconds * 1000).toFixed(1) + " ms");
        }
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
}
boot().catch((error) => {
    const status = byId("summary");
    status.textContent = error.message;
    status.setAttribute("role", "alert");
});
