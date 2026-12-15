import { pages } from "../src/app/pages";

for (const page of pages) {
  const result = Bun.spawnSync(
    [
      process.execPath,
      "node_modules/vite/bin/vite.js",
      "build",
      "--mode",
      page,
    ],
    { cwd: import.meta.dir + "/..", stdout: "inherit", stderr: "inherit" },
  );
  if (result.exitCode !== 0) process.exit(result.exitCode ?? 1);
}
