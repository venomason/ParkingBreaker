// Each enhancement keeps the original link or server-rendered form usable on its own.
function wireDialogs() {
  if (
    typeof HTMLDialogElement === "undefined" ||
    !HTMLDialogElement.prototype.showModal
  )
    return;
  for (const dialog of document.querySelectorAll<HTMLDialogElement>("dialog")) {
    dialog
      .querySelector("[data-close]")
      ?.addEventListener("click", () => dialog.close());
  }
  const example = document.querySelector<HTMLDialogElement>("#sample-letter");
  const link = document.querySelector<HTMLButtonElement>("[data-example]");
  if (example && link) {
    link.hidden = false;
    link.onclick = () => example.showModal();
  }
  const viewer = document.querySelector<HTMLDialogElement>("dialog.viewer");
  if (!viewer) return;
  const pages = Array.from(
    document.querySelectorAll<HTMLAnchorElement>(".pages a,.ticketpreview a"),
  ).filter((a) => a.querySelector("img"));
  if (!pages.length) return;
  const surface = viewer.querySelector<HTMLElement>(".viewport")!;
  const caption = viewer.querySelector<HTMLElement>("[data-caption]")!;
  caption.setAttribute("aria-live", "polite");
  const zoom = viewer.querySelector<HTMLButtonElement>("[data-zoom]")!;
  const prev = viewer.querySelector<HTMLButtonElement>("[data-prev]")!;
  const next = viewer.querySelector<HTMLButtonElement>("[data-next]")!;
  viewer.querySelector<HTMLElement>("[data-move]")!.hidden = pages.length === 1;
  let current = 0;
  const scale = (large: boolean) => {
    surface.classList.toggle("zoom", large);
    zoom.setAttribute("aria-pressed", String(large));
    zoom.textContent = large ? "Fit page" : "Zoom in";
    surface.scrollTo(0, 0);
  };
  const show = (index: number) => {
    if (!pages[index]) return;
    current = index;
    caption.textContent = "Page " + (index + 1) + " of " + pages.length;
    const img = new Image();
    img.alt = pages[index].closest(".pages")
      ? "Printable page " + (index + 1)
      : "Original ticket";
    img.src = pages[index].querySelector("img")!.src;
    img.onerror = () => {
      if (surface.contains(img))
        surface.textContent =
          "This page could not load. Close the preview and refresh to try again.";
    };
    surface.replaceChildren(img);
    prev.disabled = index === 0;
    next.disabled = index === pages.length - 1;
    scale(false);
  };
  pages.forEach((page, index) =>
    page.addEventListener("click", (e) => {
      if (e.button !== 0 || e.ctrlKey || e.shiftKey || e.altKey || e.metaKey)
        return;
      e.preventDefault();
      show(index);
      viewer.showModal();
    }),
  );
  zoom.onclick = () => scale(!surface.classList.contains("zoom"));
  prev.onclick = () => show(current - 1);
  next.onclick = () => show(current + 1);
  viewer.addEventListener("keydown", (e) => {
    if (surface.classList.contains("zoom")) return;
    if (e.key === "ArrowRight") show(current + 1);
    else if (e.key === "ArrowLeft") show(current - 1);
    else return;
    e.preventDefault();
  });
  viewer.addEventListener("close", () => surface.replaceChildren());
}
function sampleTicket() {
  for (const [field, key] of [
    ["sample", "title"],
    ["window", "document"],
  ]) {
    const select = document.querySelector<HTMLSelectElement>(
      "select[name=" + field + "]",
    );
    const label = document.querySelector<HTMLElement>(
      "[data-sample-" + key + "]",
    );
    if (!select || !label) continue;
    const update = () =>
      (label.textContent = select.selectedOptions[0]?.textContent || "");
    select.addEventListener("change", update);
    update();
  }
}
function overview() {
  const form = document.querySelector<HTMLFormElement>(".details form");
  if (!form) return;
  const count = form.querySelector<HTMLElement>("[data-count]")!;
  const files = document.querySelector<HTMLElement>("[data-file-count]")!;
  const fee = document.querySelector<HTMLElement>("[data-fee]")!;
  const service = document.querySelector<HTMLElement>("[data-mail-choice]")!;
  const statement = form.querySelector<HTMLTextAreaElement>("textarea")!;
  const evidence = form.querySelector<HTMLInputElement>("[name=evidence]")!;
  const update = () => {
    const tier = form
      .querySelector("[name=tier]:checked")
      ?.closest<HTMLElement>(".tier");
    fee.textContent = tier ? "$" + tier.dataset.cost : "—";
    service.textContent = tier?.dataset.name || "Choose a service";
    files.textContent = String(
      evidence.files?.length ||
        (form.querySelector("[name=remove_evidence]:checked")
          ? 0
          : files.dataset.existing) ||
        0,
    );
    count.textContent =
      Array.from(statement.value).length.toLocaleString("en-US") + " / 3,000";
    const optional = form.querySelector<HTMLElement>(".optional");
    if (optional)
      optional.hidden = !!form.querySelector("[name=hardship]:checked");
  };
  form.addEventListener("input", update);
  form.addEventListener("change", update);
  update();
}
wireDialogs();
sampleTicket();
overview();
