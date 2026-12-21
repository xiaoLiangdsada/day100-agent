resolver 127.0.0.11 valid=5s ipv6=off;
set $api_backend backend:8000;
set $spa frontend:81;
client_max_body_size 128k;
access_log off;
add_header X-Frame-Options DENY always;
add_header Referrer-Policy no-referrer always;
add_header X-Content-Type-Options nosniff always;
location ^~ /api/v1/admin { return 404; }
location /api/ {
    proxy_pass http://$api_backend;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Day100-Client app;
    proxy_set_header Connection "";
    proxy_read_timeout 1h;
    proxy_cache off;
    proxy_buffering off;
    gzip off;
}
location = /health { proxy_pass http://$api_backend/health; }
