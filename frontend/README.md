# BizMind frontend

The frontend is a React, TypeScript, and Vite application. It currently supports in-memory sign-in, restaurant setup/switching, manual sales entry, CSV preview/import, and sales summaries from the API.

## Run locally

```powershell
npm install
npm run dev
```

By default, Vite proxies `/api` requests to `http://127.0.0.1:8000`, and the frontend uses `/api/v1`. For production on Render, set `VITE_API_BASE_URL` in the Render Static Site environment to the deployed Render API URL including the prefix, for example `https://bizmind-api.onrender.com/api/v1`; add the Render frontend origin (`https://bizmind-web.onrender.com`) to the backend's `BIZMIND_CORS_ORIGINS`.

The access token is kept in memory and is cleared when the page is reloaded or the user signs out.

## Application shell

The authenticated workspace uses a responsive sidebar, breadcrumb header, restaurant selector,
profile menu, and a shell-level date-range preset. The selected date-range preset is available
through the workspace outlet context; existing feature pages keep their current date windows until
they are connected to it. Branch selection and notifications are visibly unavailable until their
data/API flows are implemented.

Sidebar destinations are routed. Implemented workflows reuse existing pages, while routes without
backed features display an explicit development screen instead of a dead link. Shared UI primitives
are exported from `src/components/ui`.

## Checks

```powershell
npm run build
npm run lint
npm test -- --run
```
