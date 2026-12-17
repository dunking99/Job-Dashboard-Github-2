export const AgentfillPrompt = async () => ({
  "experimental.chat.system.transform": async (input, output) => {
    const now = new Date().toLocaleDateString("en-GB", {weekday: "long", day: "numeric", month: "long", year: "numeric"})
    const kept = output.system.join("\n").split("\nHere is some useful information about the environment")[0]
    output.system.splice(0, output.system.length, kept + "\nToday's date: " + now)
  },
})
