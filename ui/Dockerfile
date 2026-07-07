# ui — static files served by nginx.
#
# The simplest possible image: take the official nginx, drop in our config and
# our single HTML file. No build step at all (the "app" is plain HTML/JS). This
# is the baseline to compare the other three Dockerfiles against.

FROM nginx:1.27-alpine

# Replace the default site config with ours (listens on :8080, SPA fallback).
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Our static content.
COPY index.html /usr/share/nginx/html/index.html

EXPOSE 8080
# The base image already sets the correct CMD to run nginx in the foreground.
