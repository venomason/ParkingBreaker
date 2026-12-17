// Read-only sample release. The embedded filesystem is the entire application.
package main

import (
	"embed"
	"fmt"
	"log"
	"net/http"
	"os"
	"strings"
	"time"
)

//go:embed public
var content embed.FS
var routes = map[string]string{"/": "index.html", "/start/": "scan.html", "/request/": "flow.html", "/terms/": "terms.html", "/help/": "help.html", "/recover/": "help.html", "/health/": "health.json", "/health": "health.json", "/healthz": "health.json", "/favicon.ico": "static/art/mark.svg", "/maintenance/": "maintenance.html"}

func serve(w http.ResponseWriter, r *http.Request) {
	h := w.Header()
	h.Set("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; connect-src 'none'")
	h.Set("X-Frame-Options", "DENY")
	h.Set("X-Content-Type-Options", "nosniff")
	h.Set("Referrer-Policy", "no-referrer")
	h.Set("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
	h.Set("X-Robots-Tag", "noindex, nofollow")
	h.Set("Cache-Control", "no-store")
	h.Set("X-ParkingBreaker-Mode", "v9-preview")
	if r.Method != "GET" && r.Method != "HEAD" {
		h.Set("Allow", "GET, HEAD")
		http.Error(w, "Preview only. Submissions are disabled.", 405)
		return
	}
	path := r.URL.Path
	file := routes[path]
	if strings.HasPrefix(path, "/static/") {
		file = path[1:]
	}
	if file == "" && routes[path+"/"] != "" {
		http.Redirect(w, r, path+"/", http.StatusTemporaryRedirect)
		return
	}
	status := 200
	if os.Getenv("PB_MAINTENANCE") == "yes" && strings.HasSuffix(file, ".html") && path != "/help/" {
		file = "maintenance.html"
		status = 503
	}
	data, err := content.ReadFile("public/" + file)
	if err != nil || file == "" {
		data, _ = content.ReadFile("public/missing.html")
		file = "missing.html"
		status = 404
	}
	typ := "text/plain; charset=utf-8"
	for suffix, t := range map[string]string{".js": "text/javascript; charset=utf-8", ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".json": "application/json"} {
		if strings.HasSuffix(file, suffix) {
			typ = t
			break
		}
	}
	h.Set("Content-Type", typ)
	h.Set("Content-Length", fmt.Sprint(len(data)))
	w.WriteHeader(status)
	if r.Method == "GET" {
		_, _ = w.Write(data)
	}
}
func main() {
	port := os.Getenv("PORT")
	if port == "" {
		port = "3000"
	}
	server := http.Server{Addr: os.Getenv("PB_BIND") + ":" + port, Handler: http.HandlerFunc(serve), ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 10 * time.Second, WriteTimeout: 15 * time.Second, IdleTimeout: 30 * time.Second, MaxHeaderBytes: 16384}
	log.Fatal(server.ListenAndServe())
}
