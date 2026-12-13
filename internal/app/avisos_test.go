package app

import (
	"errors"
	"github.com/mugar123/cines/internal/avisos"
	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
	"testing"
	"time"
)

func TestNoAlertAtQuietBoundary(t *testing.T) {
	s := avisos.Schedule{At: "21:59", Quiet: "22:00-08:00"}
	now := time.Date(2026, 1, 1, 22, 0, 0, 0, time.Local)
	store := perfil.Store{Dir: t.TempDir()}
	calls := 0
	notify := notifyOutsideQuiet(s, func() time.Time { return now }, func(n int) error { calls += n; return nil })
	r := planes.Result{Sessions: []planes.Session{{ID: 12}}}
	p := planes.Place{City: "Madrid", Radius: 5}
	if err := store.Deliver(p, &r, false, 1, notify); !errors.Is(err, errSilence) || calls != 0 {
		t.Fatal(err, calls)
	}
	now = now.Add(10 * time.Hour)
	if err := store.Deliver(p, &r, false, 1, notify); err != nil || calls != 1 {
		t.Fatal(err, calls)
	}
}
