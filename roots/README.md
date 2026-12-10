# Product fixture roots

Independent fixture projects: [library](lib/README.md), [CAD catalog](cad/README.md), and [tool](tool/README.md). Each owns its local `ci.yml` and `build.yml`. The repository-level `ci.yml` declares their locations. Shared acceptance tools remain in `_local_root/`; generated build evidence is outside all fixture roots.
