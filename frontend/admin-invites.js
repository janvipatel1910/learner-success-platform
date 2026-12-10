"use strict";

// Admin-only panel for inviting learners, tutors and admins.
// The API creates the Firebase account and returns a one-time set-up link,
// which the admin sends to the person so they can choose a password.
(() => {
  const headers = {
    "Content-Type": "application/json",
    "X-Organization-ID": pilotContext.organizationId
  };

  function field(labelText, input) {
    const label = element("label", "", labelText);
    label.append(input);
    return label;
  }

  function buildPanel() {
    const panel = element("section", "card");
    panel.id = "admin-invites";
    panel.append(
      element("p", "eyebrow", "ADMIN"),
      element("h2", "", "Invite someone to SkillPulse"),
      element(
        "p",
        "",
        "You will get a one-time set-up link to send them (for example by " +
          "email or WhatsApp). They open it to choose a password, then sign in. " +
          "Learners and tutors join the current course cohort, and everything " +
          "becomes active the first time they sign in."
      )
    );

    const form = document.createElement("form");

    const fullName = document.createElement("input");
    fullName.type = "text";
    fullName.name = "full_name";
    fullName.required = true;
    fullName.maxLength = 150;
    fullName.autocomplete = "off";

    const email = document.createElement("input");
    email.type = "email";
    email.name = "email";
    email.required = true;
    email.maxLength = 254;
    email.autocomplete = "off";

    const role = document.createElement("select");
    role.name = "role";
    [
      ["student", "Learner"],
      ["tutor", "Tutor"],
      ["admin", "Admin"]
    ].forEach(([value, label]) => {
      const option = element("option", "", label);
      option.value = value;
      role.append(option);
    });

    const submit = element("button", "", "Create invitation");
    submit.type = "submit";

    const result = element("p", "notice", "");
    result.setAttribute("role", "status");
    result.setAttribute("aria-live", "polite");
    result.hidden = true;

    form.append(
      field("Full name", fullName),
      field("Email address", email),
      field("Role", role),
      submit
    );
    const linkBox = element("div", "invite-link");
    linkBox.hidden = true;

    panel.append(form, result, linkBox);

    function showSetupLink(invited) {
      const linkInput = document.createElement("input");
      linkInput.type = "text";
      linkInput.readOnly = true;
      linkInput.value = invited.setup_link;
      linkInput.setAttribute("aria-label", `Set-up link for ${invited.email}`);
      linkInput.addEventListener("focus", () => linkInput.select());

      const copy = element("button", "", "Copy link");
      copy.type = "button";
      copy.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(invited.setup_link);
          copy.textContent = "Copied";
        } catch {
          linkInput.focus();
          copy.textContent = "Press Cmd+C to copy";
        }
      });

      linkBox.replaceChildren(
        element(
          "p",
          "",
          `Send this one-time link to ${invited.full_name} (${invited.email}). ` +
            "It lets them choose a password, then they sign in on this site. " +
            "Treat it like a password: only send it to them."
        ),
        linkInput,
        copy
      );
      linkBox.hidden = false;
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      submit.disabled = true;
      result.hidden = false;
      result.textContent = "Creating invitation…";
      linkBox.hidden = true;

      try {
        const invited = await window.skillpulseAuth.request("/admin/invitations", {
          method: "POST",
          headers,
          body: JSON.stringify({
            full_name: fullName.value.trim(),
            email: email.value.trim(),
            role: role.value,
            // One pilot cohort for now; a cohort drop-down can replace this later.
            cohort_id: pilotContext.cohortId
          })
        });
        result.textContent = `Invitation created for ${invited.email}.`;
        showSetupLink(invited);
        form.reset();
      } catch (error) {
        result.textContent = `Could not create the invitation: ${error.message}`;
      } finally {
        submit.disabled = false;
      }
    });

    return panel;
  }

  window.addEventListener("skillpulse:signed-in", (event) => {
    const user = event.detail?.user;
    const isAdmin = user?.memberships?.some(
      (membership) =>
        membership.organization_id === pilotContext.organizationId &&
        membership.role === "admin"
    );
    if (!isAdmin || document.getElementById("admin-invites")) return;

    const panel = buildPanel();
    const header = document.querySelector(".workspace-header");
    if (header) header.after(panel);
    else document.querySelector(".workspace")?.prepend(panel);

    const nav = document.querySelector(".sidebar nav");
    if (nav) {
      const link = element("a", "", "Invite people");
      link.href = "#admin-invites";
      nav.prepend(link);
    }
  });
})();
