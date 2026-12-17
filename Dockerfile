# The stock Frappe image, with our app installed on top.
#
# This is the only customisation needed. Coolify builds it during the deploy,
# so there is no separate build step and no registry involved.
#
# frappe/erpnext is used because it is the image the official Coolify guide is
# built around and it ships a ready bench. The Wakamaria app itself only needs
# frappe; erpnext simply comes along with the image.

ARG FRAPPE_VERSION=version-16
FROM frappe/erpnext:${FRAPPE_VERSION}

USER frappe

# The repo is public, so no token is needed here.
RUN bench get-app https://github.com/BENETHNGOSWE/Wakamaria-Point --branch main

# The MariaDB client in this image is newer than the MariaDB server in the
# compose file and demands TLS, which that server does not offer. Without this,
# site creation dies with "SSL is required, but the server does not support it".
RUN printf '[client]\nskip-ssl\n' > /home/frappe/.my.cnf

# Website JS/CSS. An app with no build files is not an error, hence the `|| true`.
RUN bench build --app wakamaria || true

USER root

# nginx serves /assets from /home/frappe/frappe-bench/sites/assets.
#
# Its worker runs as neither root nor frappe, and /home/frappe is mode 0770, so
# that worker cannot even enter the directory. The file is there and readable,
# but `try_files $uri =404` treats an unreachable path as missing, so every
# CSS/JS request returns 404 and the site renders unstyled.
#
# Traverse-only on /home/frappe, plus read on the built assets, is all nginx
# needs. Nothing becomes writable and no secret is exposed.
RUN chmod o+x /home/frappe \
 && chmod -R a+rX /home/frappe/frappe-bench/assets

# `bench build` does not always leave the app's own public folder linked into
# the served assets directory, and without this link the website asks for
# /assets/wakamaria/js/website.js and gets a 404, so the page never renders.
RUN chmod -R a+rX /home/frappe/frappe-bench/apps/wakamaria/wakamaria/public \
 && ln -sfn /home/frappe/frappe-bench/apps/wakamaria/wakamaria/public \
            /home/frappe/frappe-bench/assets/wakamaria
