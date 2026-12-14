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
