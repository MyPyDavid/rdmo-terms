import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

export default defineConfig({
  resolve: {
    alias: [
      { find: '@tomic/utils', replacement: fileURLToPath(new URL('./sdk/utils/src', import.meta.url)) },
      { find: /^loro-crdt$/, replacement: 'loro-crdt/web' },
    ],
  },
  build: { target: 'esnext' },
});
