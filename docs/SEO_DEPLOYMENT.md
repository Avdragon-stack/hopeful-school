# Public-site SEO deployment

## Configuration

Set the production canonical origin before building the frontend:

```env
FRONTEND_URL=https://school.example.edu.et
NEXT_PUBLIC_SITE_URL=https://school.example.edu.et
GOOGLE_SITE_VERIFICATION=
```

`NEXT_PUBLIC_SITE_URL` must contain only the public origin, without a path. Docker Compose derives it from `FRONTEND_URL`. The optional Google verification value is public metadata, not a secret.

## Published resources

- `/apply` — canonical, indexable admission landing page
- `/opengraph-image` — generated 1200 × 630 social preview
- `/robots.txt` — permits the public site and excludes private/API routes
- `/sitemap.xml` — lists the canonical admission page

Application tracking, account activation, authentication, API, and portal routes are marked `noindex`, `nofollow`, and `noarchive`. They must not be added to the sitemap.

## Launch checklist

1. Build with the final HTTPS origin.
2. Confirm `/apply` contains the production canonical URL and JSON-LD.
3. Confirm `/robots.txt` references the production sitemap URL.
4. Confirm a private route such as `/login` returns `X-Robots-Tag: noindex, nofollow, noarchive`.
5. Add the optional verification value, deploy, and verify the site in the search-console account.
6. Submit `/sitemap.xml` to the selected search engines.
7. Test `/opengraph-image` with the social platforms used by the school.

Search indexing and ranking are controlled by external search engines and cannot be guaranteed by the application.
