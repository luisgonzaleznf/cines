package app

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"testing"
	"testing/synctest"
	"time"

	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
)

func TestWatchChanges(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		var out bytes.Buffer
		start := time.Now()
		failed := errors.New("HTTP 429")
		calls := 0
		err := watchResults(t.Context(), &out, 5*time.Minute, false, func() (planes.Result, error) {
			calls++
			r := planes.Result{Sessions: []planes.Session{}}
			switch calls {
			case 1, 2:
				return r, nil
			case 3, 4, 5, 6:
				r.Found = 1
				r.Sessions = []planes.Session{{Film: "Hotel Bruma", URL: "https://example.org/a"}}
				if calls >= 4 {
					r.Sessions[0].URL = "https://example.org/b"
					r.WatchDate = "2026-12-01"
				}
				if calls >= 5 {
					r.Notices = []string{"Cobertura parcial"}
				}
				if calls == 6 {
					r.Found = 2
				}
				return r, nil
			case 7:
				return r, nil
			default:
				return r, failed
			}
		})
		if !errors.Is(err, failed) || calls != 8 {
			t.Fatal(err, calls)
		}
		lines := bytes.Split(bytes.TrimSpace(out.Bytes()), []byte("\n"))
		if len(lines) != 5 {
			t.Fatal(out.String())
		}
		for i, minute := range []int{0, 10, 20, 25, 30} {
			var event watchEvent
			if err := json.Unmarshal(lines[i], &event); err != nil {
				t.Fatal(err)
			}
			want := "cambio"
			if i == 0 {
				want = "inicial"
			}
			if event.Event != want || event.Checked.Sub(start) != time.Duration(minute)*time.Minute || event.Found != []int{0, 1, 1, 2, 0}[i] {
				t.Fatal(string(lines[i]))
			}
			if i == 2 && (len(event.Notices) != 1 || event.Sessions[0].URL != "https://example.org/b") {
				t.Fatal(string(lines[i]))
			}
		}
	})
}

func TestWatchCancel(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		ctx, cancel := context.WithCancel(t.Context())
		time.AfterFunc(time.Second, cancel)
		calls := 0
		err := watchResults(ctx, io.Discard, 5*time.Minute, false, func() (planes.Result, error) {
			calls++
			return planes.Result{}, nil
		})
		if !errors.Is(err, context.Canceled) || calls != 1 {
			t.Fatal(err, calls)
		}
	})
}

func TestWatchOnceAndGuards(t *testing.T) {
	a := App{Demo: true, Store: perfil.Store{Dir: t.TempDir()}}
	var out bytes.Buffer
	q := planes.Query{Film: "Hotel Bruma"}
	if err := a.watch(t.Context(), &out, q, 0, true); err != nil {
		t.Fatal(err)
	}
	var event watchEvent
	if err := json.Unmarshal(out.Bytes(), &event); err != nil || event.Event != "inicial" || event.Found != 1 || event.Sessions[0].Film != q.Film {
		t.Fatal(out.String(), err)
	}
	for _, q := range []planes.Query{{Mode: "pie"}, {Calendar: true}} {
		if err := a.watch(t.Context(), io.Discard, q, 5*time.Minute, true); err == nil {
			t.Fatal(q)
		}
	}
	ctx, cancel := context.WithCancel(t.Context())
	cancel()
	if err := a.watch(ctx, io.Discard, q, 4*time.Minute, false); err == nil || errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
}
