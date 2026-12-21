resolver 127.0.0.11 valid=5s ipv6=off;
set $api_backend backend:8000;
set $spa frontend:80;
client_max_body_size 2m;
access_log off;
add_header X-Frame-Options DENY always;
add_header Referrer-Policy no-referrer always;
add_header X-Content-Type-Options nosniff always;
add_header Content-Security-Policy "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; form-action 'self'; base-uri 'self'" always;
location /api/v1/admin/ {
    proxy_pass http://$api_backend;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Day100-Client admin;
    proxy_set_header Authorization "";
}
location /api/ { return 404; }
location = /health { proxy_pass http://$api_backend/health; }
location / { proxy_pass http://$spa; }
