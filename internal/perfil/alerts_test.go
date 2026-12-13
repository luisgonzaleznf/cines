package perfil

import (
	"errors"
	"github.com/mugar123/cines/internal/planes"
	"sync"
	"sync/atomic"
	"testing"
)

func TestDeliverConcurrent(t *testing.T) {
	store := Store{Dir: t.TempDir()}
	p := planes.Place{City: "Madrid", Radius: 5}
	var delivered atomic.Int32
	var wg sync.WaitGroup
	once := func() {
		r := planes.Result{Sessions: []planes.Session{{ID: 1}, {ID: 1}}}
		if err := store.Deliver(p, &r, false, 10, func(fresh []planes.Session) error {
			delivered.Add(int32(len(fresh)))
			return nil
		}); err != nil {
			t.Error(err)
		}
	}
	for range 8 {
		wg.Go(once)
	}
	wg.Wait()
	if got := delivered.Load(); got != 1 {
		t.Fatalf("%d notificaciones", got)
	}
	if err := store.ResetAlerts(); err != nil {
		t.Fatal(err)
	}
	once()
	if delivered.Load() != 2 {
		t.Fatal("no reinicia historial")
	}
}

func TestSameCoordinatesShareHistory(t *testing.T) {
	store := Store{Dir: t.TempDir()}
	for i, coords := range []string{"40.4,-3.7", "40.400, -3.700"} {
		r := planes.Result{Sessions: []planes.Session{{ID: 1}}}
		if err := store.Alerts(planes.Place{Coords: coords, Radius: 2}, &r, false, 1); err != nil || len(r.Sessions) != 1-i {
			t.Fatal(r, err)
		}
	}
}

func TestFailedNotificationRetries(t *testing.T) {
	store := Store{Dir: t.TempDir()}
	p := planes.Place{City: "Madrid", Radius: 5}
	r := planes.Result{Sessions: []planes.Session{{ID: 42}}}
	failed := errors.New("sin notificación")
	if err := store.Deliver(p, &r, false, 10, func([]planes.Session) error { return failed }); !errors.Is(err, failed) {
		t.Fatal(err)
	}
	if err := store.Alerts(p, &r, false, 10); err != nil || len(r.Sessions) != 1 {
		t.Fatal(r, err)
	}
}
