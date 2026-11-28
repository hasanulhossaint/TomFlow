import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import path from 'path';
import {defineConfig} from 'vite';

export default defineConfig(() => {
  let resolvedOutDir = path.resolve(__dirname, 'dist');
  return {
    base: './',
    plugins: [
      react(),
      tailwindcss(),
      // Copies unbundled static assets into the resolved build output folder (dist or docs)
      {
        name: 'copy-unbundled-src-assets',
        apply: 'build',
        configResolved(resolvedConfig) {
          resolvedOutDir = path.resolve(__dirname, resolvedConfig.build.outDir || 'dist');
        },
        closeBundle(error?: Error): void {
          if (error) {
            return;
          }
          const srcAssets = path.resolve(__dirname, 'src/assets');
          const outAssets = path.resolve(resolvedOutDir, 'src/assets');
          if (fs.existsSync(resolvedOutDir) && fs.existsSync(srcAssets)) {
            fs.cpSync(srcAssets, outAssets, {recursive: true, force: true});
          }
          const siteVendorSrc = path.resolve(__dirname, 'site/vendor');
          const siteVendorOut = path.resolve(resolvedOutDir, 'site/vendor');
          if (fs.existsSync(resolvedOutDir) && fs.existsSync(siteVendorSrc)) {
            fs.cpSync(siteVendorSrc, siteVendorOut, {recursive: true, force: true});
          }
          const bundleSrc = path.resolve(__dirname, 'site/windows-bundle.js');
          const bundleOut = path.resolve(resolvedOutDir, 'site/windows-bundle.js');
          if (fs.existsSync(resolvedOutDir) && fs.existsSync(bundleSrc)) {
            fs.mkdirSync(path.dirname(bundleOut), {recursive: true});
            fs.copyFileSync(bundleSrc, bundleOut);
          }
          const logoSrc = path.resolve(__dirname, 'site/logo.svg');
          const logoOut = path.resolve(resolvedOutDir, 'site/logo.svg');
          if (fs.existsSync(resolvedOutDir) && fs.existsSync(logoSrc)) {
            fs.mkdirSync(path.dirname(logoOut), {recursive: true});
            fs.copyFileSync(logoSrc, logoOut);
          }
          const noJekyllOut = path.resolve(resolvedOutDir, '.nojekyll');
          if (fs.existsSync(resolvedOutDir)) {
            fs.writeFileSync(noJekyllOut, '');
          }
        },
      },
    ],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
      },
    },
    server: {
      // HMR is disabled in AI Studio via DISABLE_HMR env var.
      // Do not modify—file watching is disabled to prevent flickering during agent edits.
      hmr: process.env.DISABLE_HMR !== 'true',
      // Disable file watching when DISABLE_HMR is true to save CPU during agent edits.
      watch: process.env.DISABLE_HMR === 'true' ? null : {},
    },
  };
});
