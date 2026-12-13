package perfil

import (
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"syscall"

	"github.com/mugar123/cines/internal/planes"
)

// Alerts persists only a digest per zone and movie. A missed session or
// provider outage must not cause duplicates on the next successful query.
func (s Store) Alerts(p planes.Place, result *planes.Result, demo bool, limit int) error {
	return s.Deliver(p, result, demo, limit, nil)
}

// Keep scheduled notifications and concurrent terminal invocations from
// consuming the same item. The OS releases the lock even after a crash.
func (s Store) lockHistory() (func(), error) {
	if err := os.MkdirAll(s.Dir, 0700); err != nil {
		return nil, err
	}
	f, err := os.OpenFile(filepath.Join(s.Dir, "alertas.lock"), os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return nil, err
	}
	if err = syscall.Flock(int(f.Fd()), syscall.LOCK_EX); err != nil {
		f.Close()
		return nil, err
	}
	return func() { _ = f.Close() }, nil
}

func (s Store) ResetAlerts() error {
	unlock, err := s.lockHistory()
	if err != nil {
		return err
	}
	defer unlock()
	return s.Write("alertas.json", map[string]bool{})
}

func (s Store) Deliver(p planes.Place, result *planes.Result, demo bool, limit int, notify func([]planes.Session) error) error {
	if p.Coords != "" {
		lat, lon, err := planes.Coords(p.Coords)
		if err != nil {
			return err
		}
		p.Coords = fmt.Sprintf("%g,%g", lat, lon)
	}
	unlock, err := s.lockHistory()
	if err != nil {
		return err
	}
	defer unlock()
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
	if notify != nil {
		if err := notify(fresh); err != nil {
			return err
		}
	}
	return s.Write(file, seen)
}
