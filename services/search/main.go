// search-service — Go, standard library ONLY (no third-party packages).
//
// It does NOT talk to Postgres. Instead it calls contacts-service over HTTP
// (k8s service discovery: the hostname "contacts-service" resolves via cluster
// DNS) and filters the results by a query string. Using only the stdlib means
// the compiled binary has no C dependencies, so the Docker image can be a tiny
// static binary on `scratch`/distroless — the "12 MB vs 900 MB image" lesson.
package main

import (
	"encoding/json"
	"log"
	"net/http"
	"os"
	"strings"
	"time"
)

// Contact mirrors the JSON shape returned by contacts-service.
type Contact struct {
	ID    int    `json:"id"`
	Name  string `json:"name"`
	Phone string `json:"phone"`
}

// contactsURL is where contacts-service lives inside the cluster. In Kubernetes
// this is injected as an env var ("http://contacts-service:8000") from the
// ConfigMap; the default keeps local `go run` working.
func contactsURL() string {
	if v := os.Getenv("CONTACTS_URL"); v != "" {
		return v
	}
	return "http://localhost:8000"
}

var httpClient = &http.Client{Timeout: 5 * time.Second}

// healthHandler is the target for the k8s liveness/readiness probes.
func healthHandler(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{
		"status":  "ok",
		"service": "search-service",
	})
}

// searchHandler fetches all contacts from contacts-service and returns those
// whose name or phone contains the ?q= substring (case-insensitive).
func searchHandler(w http.ResponseWriter, r *http.Request) {
	q := strings.ToLower(strings.TrimSpace(r.URL.Query().Get("q")))

	resp, err := httpClient.Get(contactsURL() + "/contacts")
	if err != nil {
		http.Error(w, "cannot reach contacts-service: "+err.Error(), http.StatusBadGateway)
		return
	}
	defer resp.Body.Close()

	var all []Contact
	if err := json.NewDecoder(resp.Body).Decode(&all); err != nil {
		http.Error(w, "bad response from contacts-service: "+err.Error(), http.StatusBadGateway)
		return
	}

	// Empty query returns everything; otherwise filter by substring match.
	matches := make([]Contact, 0, len(all))
	for _, c := range all {
		if q == "" ||
			strings.Contains(strings.ToLower(c.Name), q) ||
			strings.Contains(strings.ToLower(c.Phone), q) {
			matches = append(matches, c)
		}
	}
	writeJSON(w, http.StatusOK, matches)
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func main() {
	http.HandleFunc("/health", healthHandler)
	http.HandleFunc("/search", searchHandler)

	log.Println("search-service listening on :8080")
	if err := http.ListenAndServe(":8080", nil); err != nil {
		log.Fatal(err)
	}
}
