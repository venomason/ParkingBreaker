// All controls remain in one form so edits and file selections survive Back.
function guide(form: HTMLFormElement) {
  const panels = Array.from(
    form.querySelectorAll<HTMLElement>("[data-section]"),
  );
  const title = document.querySelector<HTMLElement>("[data-section-title]")!;
  const meter = document.querySelector<HTMLElement>("[data-section-progress]")!;
  const facts = document.querySelector<HTMLElement>("[data-back-facts]");
  const controls = form.querySelector<HTMLElement>("[data-section-controls]")!;
  const back = controls.querySelector<HTMLButtonElement>(
    "[data-previous-section]",
  )!;
  const next = controls.querySelector<HTMLButtonElement>(
    "[data-next-section]",
  )!;
  const statement = form.querySelector<HTMLTextAreaElement>("textarea")!;
  const last = panels.length - 1;
  let current = 0;
  const locate = (node: Element | null) =>
    panels.findIndex((p) => p.contains(node));
  function display(index: number, focus = true) {
    current = index;
    panels.forEach((p, i) => (p.hidden = i !== index));
    title.textContent = panels[index].dataset.section!;
    meter.querySelector("span")!.textContent =
      "Details " + (index + 1) + " of " + panels.length;
    meter.querySelector("progress")!.value = index + 1;
    back.hidden = index === 0;
    next.hidden = index === last;
    if (facts) facts.hidden = index !== 0;
    if (focus) {
      title.focus({ preventScroll: true });
      if (title.getBoundingClientRect().top < 0)
        title.scrollIntoView({ block: "start" });
    }
  }
  const validate = (index: number) => {
    const length = Array.from(statement.value.trim()).length;
    statement.setCustomValidity(
      length < 15 || length > 3000
        ? "Please enter 15 to 3,000 characters."
        : "",
    );
    for (const field of panels[index].querySelectorAll<
      HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
    >("input,textarea,select")) {
      if (!field.validity.valid) {
        if (index !== current) display(index);
        field.reportValidity();
        return false;
      }
    }
    return true;
  };
  const advance = () => {
    if (current < last && validate(current)) display(current + 1);
  };
  next.onclick = advance;
  back.onclick = () => display(Math.max(0, current - 1));
  statement.addEventListener("input", () => statement.setCustomValidity(""));
  form.addEventListener("submit", (e) => {
    if (current < last) {
      e.preventDefault();
      e.stopImmediatePropagation();
      advance();
      return;
    }
    if (!panels.every((_, i) => validate(i))) {
      e.preventDefault();
      e.stopImmediatePropagation();
    }
  });
  document
    .querySelectorAll<HTMLAnchorElement>("[data-error] a[href^='#']")
    .forEach((link) => {
      link.onclick = () => {
        const field = document.getElementById(link.hash.slice(1));
        const index = locate(field);
        if (index >= 0) display(index, false);
      };
    });
  // Native form validation is untouched if scripting is unavailable.
  display(
    Math.max(0, locate(form.querySelector('[aria-invalid="true"]'))),
    false,
  );
  form.noValidate = true;
  controls.hidden = false;
  meter.hidden = false;
}
document.querySelectorAll<HTMLFormElement>("[data-sections]").forEach(guide);
