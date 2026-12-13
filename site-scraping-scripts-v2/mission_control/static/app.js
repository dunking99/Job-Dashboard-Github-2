// the AI account dropdown in the top bar
const box = document.getElementById("account");
const note = document.getElementById("account-note");
let saved = "";

fetch("api/ai-account").then(r => r.json()).then(d => {
  for (const a of d.accounts) box.add(new Option(a.label, a.id));
  saved = d.accounts.some(a => a.id === d.selected) ? d.selected : "";
  box.value = saved;
  box.disabled = !d.accounts.length;
  if (!d.accounts.length) note.textContent = "No accounts found";
}).catch(() => { note.textContent = "Could not load accounts"; });

box.addEventListener("change", async () => {
  try {
    const r = await fetch("api/ai-account", {method: "POST", headers: {"Content-Type": "application/json"},
                                             body: JSON.stringify({connection: box.value})});
    if (!r.ok) throw new Error();
    saved = box.value;
    note.textContent = "Saved";
  } catch {
    box.value = saved;
    note.textContent = "Not saved";
  }
  setTimeout(() => { note.textContent = ""; }, 2500);
});
