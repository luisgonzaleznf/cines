package app

import (
	"context"
	"encoding/json"
	"io"
	"slices"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

type watchEvent struct {
	Event   string    `json:"evento"`
	Checked time.Time `json:"consultado_en"`
	planes.Result
}

func (a App) watch(ctx context.Context, w io.Writer, q planes.Query, interval time.Duration, once bool) error {
	if q.Calendar || q.Mode != "" {
		return usageErrorf("el seguimiento no admite --agenda ni --modo. Usa --ocupado, --ida y --vuelta")
	}
	if !once && interval < 5*time.Minute {
		return usageErrorf("el intervalo mínimo de seguimiento es de 5 minutos")
	}
	return watchResults(ctx, w, interval, once, func() (planes.Result, error) {
		return a.search(ctx, q, false)
	})
}

func watchResults(ctx context.Context, w io.Writer, interval time.Duration, once bool, search func() (planes.Result, error)) error {
	enc := json.NewEncoder(w)
	enc.SetEscapeHTML(false)
	var last planes.Result
	event := "inicial"
	for {
		if err := ctx.Err(); err != nil {
			return err
		}
		current, err := search()
		if err != nil {
			return err
		}
		if event == "inicial" || !sameListings(last, current) {
			if err := enc.Encode(watchEvent{event, time.Now().UTC(), current}); err != nil {
				return err
			}
			last = current
			event = "cambio"
		}
		if once {
			return nil
		}
		// Wait a full interval after each search, even if the provider was slow.
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(interval):
		}
	}
}

// Search orders the sessions. Ignore rotating affiliate links and the
// local export timestamp, which can change without affecting the listings.
func sameListings(a, b planes.Result) bool {
	return a.Source == b.Source && a.Zone == b.Zone && a.Date == b.Date &&
		a.Found == b.Found && slices.Equal(a.Notices, b.Notices) &&
		slices.EqualFunc(a.Sessions, b.Sessions, func(x, y planes.Session) bool {
			x.URL, y.URL = "", ""
			return x == y
		})
}
