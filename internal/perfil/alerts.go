package perfil

import (
	"crypto/sha256"
	"fmt"

	"cines.local/cines/internal/planes"
)

// Alerts persists only a digest per zone and movie. A missed session or
// provider outage must not cause duplicates on the next successful query.
func (s Store) Alerts(p planes.Place, result *planes.Result, demo bool, limit int) error {
	file := "alertas.json"
	if demo {
		file = "alertas-demo.json"
	}
	if limit == 0 {
		limit = 10
	}
	seen := map[string]bool{}
	if err := s.Read(file, &seen); err != nil {
		return err
	}
	if seen == nil {
		seen = map[string]bool{}
	}
	fresh := []planes.Session{}
	total := 0
	batch := map[string]bool{}
	for _, v := range result.Sessions {
		movie := fmt.Sprint(v.ID)
		if v.ID == 0 {
			movie = planes.Key(v.Film)
		}
		key := fmt.Sprintf("%x", sha256.Sum256([]byte(fmt.Sprintf("%s|%s|%g|%s", planes.Key(p.City), p.Coords, p.Radius, movie))))
		if seen[key] || batch[key] {
			continue
		}
		total++
		batch[key] = true
		if len(fresh) >= limit {
			continue
		}
		seen[key] = true
		fresh = append(fresh, v)
	}
	result.Sessions = fresh
	result.Found = total
	if len(fresh) == 0 {
		return nil
	}
	return s.Write(file, seen)
}
