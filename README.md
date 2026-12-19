# Mangalore Taxi Corporation

Online taxi booking website and admin dispatch portal powered by **Cloudflare Workers** + **Cloudflare D1**.

## Project Structure

```text
├── public/                 # Static site (index.html, admin.html, css/, js/, assets/)
├── src/index.ts            # Cloudflare Worker API (/api/bookings, /api/enquiries, /api/admin/*)
├── migrations/0001_init.sql# Cloudflare D1 database schema
├── wrangler.jsonc          # Cloudflare Workers & D1 configuration
└── .dev.vars.example       # Local development secrets template
```

## Local Development

```bash
# 1. Install dependencies
npm install

# 2. Create local secrets file and edit it with your admin password
cp .dev.vars.example .dev.vars

# 3. Apply D1 schema locally
npx wrangler d1 migrations apply mangalore-taxi-db --local

# 4. Start local dev server
npm run dev
```

## Deploy to Cloudflare Workers

```bash
# 1. Log in to Cloudflare
npx wrangler login

# 2. Create the D1 database (copy the returned database_id into wrangler.jsonc)
npx wrangler d1 create mangalore-taxi-db

# 3. Apply database migrations to production D1
npx wrangler d1 migrations apply mangalore-taxi-db --remote

# 4. Deploy Worker + static site
npm run deploy

# 5. Set production admin secrets
npx wrangler secret put ADMIN_PASSWORD
npx wrangler secret put SESSION_SECRET
```

Update `ADMIN_EMAIL` in `wrangler.jsonc` if you want to change the admin login email.
