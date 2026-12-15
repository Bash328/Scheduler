// Starts the "Publish scheduled posts" workflow every 10 minutes.
// GitHub's own schedule can be hours late or skip runs entirely, so this is the main trigger.
// It only presses "Run workflow"; scheduler.py still decides what is due, so extra runs post nothing.
export default {
  async scheduled(_event, env) {
    const res = await fetch(
      "https://api.github.com/repos/Bash328/scheduler/actions/workflows/post.yml/dispatches",
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GH_TOKEN}`,
          Accept: "application/vnd.github+json",
          "X-GitHub-Api-Version": "2022-11-28",
          "User-Agent": "varsitystart-post-trigger",
        },
        body: JSON.stringify({ ref: "main" }),
      },
    );
    if (!res.ok) console.log(`dispatch failed: ${res.status} ${await res.text()}`);
  },
};
