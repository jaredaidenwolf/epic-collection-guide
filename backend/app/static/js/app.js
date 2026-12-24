// Owned / read / want, kept in localStorage until there are user accounts.
// Keyed by slug, which survives a re-seed; database ids don't.
function volumeStatus(slug) {
  const key = `vol_${slug}`;
  const empty = { owned: false, read: false, want: false };
  const load = () => {
    try {
      return { ...empty, ...JSON.parse(localStorage.getItem(key)) };
    } catch {
      return { ...empty }; // storage is blocked, or the value isn't JSON
    }
  };
  return {
    status: load(),
    init() {
      // Going back to the grid restores the page as it was left, so re-read what
      // the detail page (pageshow) or another tab (storage) may have changed.
      const sync = () => { this.status = load(); };
      window.addEventListener("pageshow", sync);
      window.addEventListener("storage", sync);
    },
    toggle(field) {
      this.status[field] = !this.status[field];
      try {
        localStorage.setItem(key, JSON.stringify(this.status));
      } catch {
        // storage is blocked: the button still works until the page closes
      }
    },
  };
}
