"use strict";

// Cohort insights for tutors: compares how confident learners say they are
// (their Green / Yellow / Red rating after class) with how they actually
// score on quizzes and exams, topic by topic.
(() => {
  const path = `/catalog/courses/${pilotContext.courseId}` +
    `/cohorts/${pilotContext.cohortId}/insights`;
  const headers = { "X-Organization-ID": pilotContext.organizationId };

  function note(text) {
    const node = element("p", "notice", text);
    node.setAttribute("role", "status");
    return node;
  }

  function percent(value) {
    return value === null || value === undefined ? "—" : `${Math.round(value)}%`;
  }

  function scoreBar(score) {
    const wrap = element("div", "insight-bar");
    const label = element("span", "insight-bar-label", percent(score));
    if (score === null || score === undefined) {
      wrap.append(label);
      return wrap;
    }
    const track = element("span", "insight-bar-track");
    const fill = element("span", "insight-bar-fill");
    fill.style.width = `${Math.max(0, Math.min(100, score))}%`;
    if (score < 60) fill.classList.add("low");
    else if (score < 80) fill.classList.add("mid");
    track.append(fill);
    track.setAttribute("aria-hidden", "true");
    wrap.append(track, label);
    return wrap;
  }

  function topicTable(topics, minimum) {
    const table = document.createElement("table");
    const head = document.createElement("thead");
    const headRow = document.createElement("tr");
    ["Topic", "Quiz score", "Answers", "Learners' own rating", ""].forEach(
      (label) => headRow.append(element("th", "", label))
    );
    head.append(headRow);

    const body = document.createElement("tbody");
    topics.forEach((topic) => {
      const row = document.createElement("tr");
      const scoreCell = element("td", "");
      scoreCell.append(scoreBar(topic.quiz_score));

      const ratingCell = element("td", "insight-ratings");
      if (topic.understanding_checks) {
        [["green", topic.green], ["yellow", topic.yellow], ["red", topic.red]]
          .forEach(([colour, count]) => {
            const chip = element("span", `insight-chip ${colour}`, String(count));
            chip.title = `${count} chose ${colour[0].toUpperCase()}${colour.slice(1)}`;
            ratingCell.append(chip);
          });
      } else {
        ratingCell.textContent = "No ratings yet";
      }

      const flagCell = element("td", "");
      if (topic.reteach) {
        flagCell.append(element("span", "insight-flag", "Re-teach"));
      } else if (topic.answers && topic.answers < minimum) {
        flagCell.append(element("span", "insight-muted", "Too few answers"));
      }

      row.append(
        element("td", "", topic.topic_title),
        scoreCell,
        element("td", "", String(topic.answers)),
        ratingCell,
        flagCell
      );
      body.append(row);
    });

    table.append(head, body);
    const scroll = element("div", "table-scroll");
    scroll.append(table);
    return scroll;
  }

  function learnerList(items, emptyText, describe) {
    if (!items.length) return note(emptyText);
    const list = element("ul", "insight-list");
    items.forEach((item) => {
      const entry = element("li", "");
      entry.append(
        element("strong", "", item.full_name),
        element("span", "insight-topic", ` · ${item.topic_title}`),
        element("p", "", describe(item))
      );
      list.append(entry);
    });
    return list;
  }

  function render(report, target) {
    const t = report.thresholds;
    target.replaceChildren();

    target.append(
      element("h3", "", "Topics"),
      element(
        "p",
        "insight-help",
        `"Re-teach" means the cohort answered fewer than ${t.reteach_below}% ` +
          `correctly, from at least ${t.minimum_answers} answers.`
      ),
      topicTable(report.topics, t.minimum_answers),

      element("h3", "", "Hidden strugglers"),
      element(
        "p",
        "insight-help",
        "Said they understood (mostly Green) but are scoring low. " +
          "They may not ask for help, so check in with them."
      ),
      learnerList(
        report.hidden_strugglers,
        "Nobody at the moment. Everyone who feels confident is scoring well.",
        (item) =>
          `Felt ${percent(item.average_confidence)} confident, ` +
          `scored ${percent(item.quiz_score)} on ${item.answers} answers.`
      ),

      element("h3", "", "Doing well but unsure"),
      element(
        "p",
        "insight-help",
        "Chose Yellow or Red but are scoring well. A word of encouragement may help."
      ),
      learnerList(
        report.doubting_achievers,
        "Nobody at the moment.",
        (item) =>
          `Felt ${percent(item.average_confidence)} confident, ` +
          `but scored ${percent(item.quiz_score)} on ${item.answers} answers.`
      )
    );

    const how = element("details", "topic-details insight-method");
    how.append(
      element("summary", "", "How this is worked out"),
      element(
        "p",
        "",
        "Confidence comes from each learner's rating after class: " +
          "Green = 100%, Yellow = 60%, Red = 20%. Quiz score is the share of " +
          "practice quiz, module check and exam questions on that topic " +
          "they answered correctly."
      ),
      element(
        "p",
        "",
        `A learner is only compared on a topic once they have at least ` +
          `${t.minimum_answers} answers there. Hidden strugglers: confidence ` +
          `${t.confident_at_least}% or more, score below ${t.struggling_below}%. ` +
          `Doing well but unsure: confidence ${t.unsure_at_most}% or less, ` +
          `score ${t.strong_at_least}% or more.`
      ),
      element(
        "p",
        "",
        `Based on ${report.total_answers} answers from ` +
          `${report.learners_with_answers} learners. Small numbers can mislead, ` +
          "so use this as a prompt to talk to learners, not as a verdict."
      )
    );
    target.append(how);
  }

  async function load(target, refresh) {
    refresh.disabled = true;
    target.replaceChildren(note("Loading cohort insights…"));
    try {
      const report = await window.skillpulseAuth.request(path, { headers });
      render(report, target);
    } catch (error) {
      target.replaceChildren(note(`Could not load cohort insights: ${error.message}`));
    } finally {
      refresh.disabled = false;
    }
  }

  window.addEventListener("skillpulse:signed-in", (event) => {
    const user = event.detail?.user;
    const isTutor = user?.memberships?.some(
      (membership) =>
        membership.organization_id === pilotContext.organizationId &&
        membership.role === "tutor"
    );
    if (!isTutor || document.getElementById("tutor-insights")) return;

    const panel = element("section", "card");
    panel.id = "tutor-insights";
    const refresh = element("button", "", "Refresh insights");
    refresh.type = "button";
    const content = element("div", "");
    panel.append(
      element("p", "eyebrow", "COHORT INSIGHTS"),
      element("h2", "", "Confidence vs quiz results"),
      element(
        "p",
        "",
        "Compare how confident learners say they are with how they actually score, topic by topic."
      ),
      refresh,
      content
    );
    refresh.addEventListener("click", () => load(content, refresh));

    const dashboard = document.getElementById("tutor-dashboard");
    if (dashboard) dashboard.after(panel);
    else document.querySelector(".workspace-header")?.after(panel);

    const nav = document.querySelector(".sidebar nav");
    if (nav) {
      const link = element("a", "", "Cohort Insights");
      link.href = "#tutor-insights";
      const after = nav.querySelector('a[href="#tutor-understanding"]');
      if (after) after.after(link);
      else nav.append(link);
    }

    load(content, refresh);
  });
})();
