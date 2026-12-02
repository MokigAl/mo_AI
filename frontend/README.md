# moAI React frontend

A new mobile-first React + TypeScript UI foundation, built with Vite, Tailwind CSS, Framer Motion and Lucide icons.

## Local development

```bash
cd frontend
npm install
npm run dev
```

## Production build

```bash
npm run build
```

Vite outputs the bundle to `../static/react-ui`. The current FastAPI application remains the production entry point until API compatibility, authentication, streaming responses and deployment routing are verified. This is intentional: do not replace the live UI with an unverified client.

## Current migration scope

- Responsive dark-first app shell and light theme toggle
- Animated navigation drawer and screen transitions
- Edge-swipe drawer gesture and reduced-motion support
- Chat composer, quick-action prompts and message UI
- Overview/tools, customization, memory and plugin screens
- Agent access status with explicit safety boundary

## Integration work still required

The existing backend chat contract must be mapped and tested before enabling live chat in this UI. Memory and theme state are currently local UI state; plugin catalog, account/security and notification management require backend endpoints. Do not describe those as persistent or connected until implemented.
