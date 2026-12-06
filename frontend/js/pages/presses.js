/* 奶酪成熟窖 · 压榨成型 */
(function () {
  const api = "/api/presses";
  const title = "压榨成型";
  async function refresh() {
    const rows = await CC.get(api);
    CC.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await CC.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }
  function bind() {
    CC.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => CC.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await CC.post(api, body);
        CC.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) { CC.flash(ex, true); }
    };
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const ref = document.getElementById("cross-ref").value.trim();
        const out = await CC.get("/api/gate/snapshot?ref=" + encodeURIComponent(ref));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        CC.renderReadiness(document.getElementById("readiness-box"), out.readiness);
      } catch (ex) { CC.flash(ex, true); }
    };
    document.getElementById("btn-badge").onclick = async () => {
      const press = document.getElementById("badge-press").value.trim();
      const el = document.getElementById("badge-out");
      if (!press) { CC.flash("请填 press_no", true); return; }
      try {
        const out = await CC.get("/api/presses/" + encodeURIComponent(press) + "/migration-badge");
        if (!out.badge) {
          el.innerHTML = '<span class="chip warn">无迁移徽</span> <span class="muted">无正式换槽（草稿/缺端不出徽）</span>';
        } else {
          const b = out.badge;
          el.innerHTML = `<span class="chip ok">${b.badge}</span> ` +
            `<span class="muted">${b.from_brine} → ${b.to_brine} · ${b.move_no} · ${b.updated_at || ""}</span>`;
        }
      } catch (ex) { CC.flash(ex, true); }
    };
  }
  function start() {
    bind();
    setTimeout(async () => {
      try { await CC.boot(title); await refresh(); }
      catch (e) { CC.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
