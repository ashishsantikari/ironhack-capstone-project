// @ts-check
import { defineConfig } from 'astro/config';

import react from '@astrojs/react';
import tailwindcss from '@tailwindcss/vite';

// https://astro.build/config
export default defineConfig({
  integrations: [react()],
  vite: {
    plugins: [tailwindcss()],
    server: {
      port: 4321,
      host: true,
      proxy: {
        '/chat': 'http://localhost:8000',
        '/stream': 'http://localhost:8000',
        '/health': 'http://localhost:8000',
        '/status': 'http://localhost:8000',
        '/reset': 'http://localhost:8000',
      },
    },
  },
  output: 'static',
  prefetch: false,
});