import path from "node:path";
import { pathToFileURL } from "node:url";

const root = path.resolve(import.meta.dirname, "../..");
const frontend = path.join(root, "frontend");
const vite = path.join(frontend, "node_modules/vite/bin/vite.js");
process.env.VITE_API_URL = "";
process.env.VITE_DEV_PROXY_TARGET = "http://127.0.0.1:8866";
process.env.VITE_FRONTEND_VALIDATION_MODE = "false";
process.chdir(frontend);
process.argv = [process.argv[0], vite, "--host", "127.0.0.1", "--port", "5526", "--strictPort"];
await import(pathToFileURL(vite).href);
