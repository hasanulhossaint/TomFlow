import express from "express";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import JSZip from "jszip";
import { createServer as createViteServer } from "vite";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const BUNDLE_DIR = path.resolve(__dirname, "tomflow_windows");

function readBundleFiles(): Array<{ name: string; content: string; sizeBytes: number; lines: number }> {
  if (!fs.existsSync(BUNDLE_DIR)) {
    return [];
  }
  const entries = fs.readdirSync(BUNDLE_DIR, { withFileTypes: true });
  const files: Array<{ name: string; content: string; sizeBytes: number; lines: number }> = [];

  for (const entry of entries) {
    if (!entry.isFile()) continue;
    const fullPath = path.join(BUNDLE_DIR, entry.name);
    const content = fs.readFileSync(fullPath, "utf-8");
    const stats = fs.statSync(fullPath);
    files.push({
      name: entry.name,
      content,
      sizeBytes: stats.size,
      lines: content.split(/\r?\n/).length,
    });
  }

  const order = [
    "README.md",
    "build_exe.bat",
    "run_app.bat",
    "requirements.txt",
    "main.py",
    "main_window.py",
    "hud_widget.py",
    "hotkey_engine.py",
    "audio_engine.py",
    "gemini_engine.py",
    "config_store.py",
    "make_icon.py",
  ];

  files.sort((a, b) => {
    const ia = order.indexOf(a.name);
    const ib = order.indexOf(b.name);
    if (ia !== -1 && ib !== -1) return ia - ib;
    if (ia !== -1) return -1;
    if (ib !== -1) return 1;
    return a.name.localeCompare(b.name);
  });

  return files;
}

async function startServer() {
  const app = express();
  const PORT = Number(process.env.PORT) || 3000;

  app.get("/api/bundle-files", (_req, res) => {
    try {
      const files = readBundleFiles();
      res.json({ files });
    } catch (error) {
      res.status(500).json({ error: error instanceof Error ? error.message : "Failed to read Windows package files." });
    }
  });

  app.get("/api/download-zip", async (_req, res) => {
    try {
      const files = readBundleFiles();
      if (files.length === 0) {
        res.status(404).json({ error: "Windows package files not found." });
        return;
      }

      const zip = new JSZip();
      const folder = zip.folder("TomFlow-Windows");
      if (!folder) {
        res.status(500).json({ error: "Failed to initialize ZIP folder." });
        return;
      }

      for (const file of files) {
        // Normalize Windows CRLF for .bat files so cmd.exe executes reliably
        const normalized = file.name.endsWith(".bat")
          ? file.content.replace(/\r?\n/g, "\r\n")
          : file.content;
        folder.file(file.name, normalized);
      }

      const buffer = await zip.generateAsync({
        type: "nodebuffer",
        compression: "DEFLATE",
        compressionOptions: { level: 6 },
      });

      res.setHeader("Content-Type", "application/zip");
      res.setHeader("Content-Disposition", 'attachment; filename="TomFlow-Windows.zip"');
      res.setHeader("Content-Length", String(buffer.length));
      res.send(buffer);
    } catch (error) {
      res.status(500).json({ error: error instanceof Error ? error.message : "Failed to package ZIP archive." });
    }
  });

  if (process.env.NODE_ENV === "production") {
    const distDir = path.resolve(__dirname, "dist");
    app.use(express.static(distDir));
    app.get("*", (_req, res) => {
      res.sendFile(path.join(distDir, "index.html"));
    });
  } else {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa",
    });
    app.use(vite.middlewares);
  }

  app.listen(PORT, "0.0.0.0", () => {
    console.log(`TomFlow packager server running on http://localhost:${PORT}`);
  });
}

startServer();
