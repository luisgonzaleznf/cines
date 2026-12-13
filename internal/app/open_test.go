package app

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"

	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
)

func TestOpenTicketDemo(t *testing.T) {
	a := App{Demo: true, Store: perfil.Store{Dir: t.TempDir()}}
	q := planes.Query{Film: "La última órbita", Limit: 1}
	for _, tc := range []struct {
		at    string
		found int
	}{{"", 3}, {"22:40", 1}, {"22:41", 0}} {
		var buf bytes.Buffer
		if err := a.openTicket(t.Context(), &buf, q, tc.at, nil); err != nil {
			t.Fatal(err)
		}
		var got ticketResult
		if err := json.Unmarshal(buf.Bytes(), &got); err != nil || got.Opened || got.Found != tc.found || got.Message == "" {
			t.Fatal(buf.String(), err)
		}
		if tc.found == 1 && (len(got.Sessions) != 1 || !strings.Contains(got.Sessions[0].Start, "T22:40:00")) {
			t.Fatal(got)
		}
	}
	for _, at := range []string{"9:15", "24:00", "10:60", "19:30:00"} {
		if err := a.openTicket(t.Context(), &bytes.Buffer{}, q, at, nil); err == nil {
			t.Errorf("hora aceptada: %s", at)
		}
	}
}

func TestOpenTicketBrowser(t *testing.T) {
	const base = "https://www.carteleracines.es/tickets/click/"
	const link = base + "h/1234567890abcdef1234567890abcdef/s/mcp/l/madrid/"
	yes, no := true, false
	for _, tc := range []struct {
		name     string
		browser  *bool
		found    int
		link     string
		wantOpen bool
	}{
		{"auto redirected", nil, 1, link, false}, {"disabled", &no, 1, link, false}, {"forced", &yes, 1, link, true},
		{"truncated", &yes, 2, link, false}, {"missing", &yes, 1, "", false},
		{"http", &yes, 1, "http://www.carteleracines.es/tickets/click/x", false},
		{"credentials", &yes, 1, "https://evil.test@www.carteleracines.es/tickets/click/x", false},
		{"wrong domain", &yes, 1, "https://www.carteleracines.es.evil.test/tickets/click/x", false},
		{"wrong path", &yes, 1, "https://www.carteleracines.es/admin", false},
		{"query", &yes, 1, base + "x?dest=https://evil.test", false},
		{"traversal", &yes, 1, base + "../x", false}, {"encoded", &yes, 1, base + "%2e%2e/x", false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var buf bytes.Buffer
			data := planes.Result{Found: tc.found, Sessions: []planes.Session{{URL: tc.link}}}
			calls := 0
			err := writeTicket(t.Context(), &buf, data, tc.browser, func(_ context.Context, s string) error {
				calls++
				if s != link {
					t.Fatal(s)
				}
				return nil
			})
			if err != nil {
				t.Fatal(err)
			}
			var got ticketResult
			if err := json.Unmarshal(buf.Bytes(), &got); err != nil || got.Opened != tc.wantOpen || (calls == 1) != tc.wantOpen || calls > 1 {
				t.Fatal(buf.String(), calls, err)
			}
			wantURL := ""
			if tc.link == link {
				wantURL = link
			}
			if len(got.Sessions) != 1 || got.Sessions[0].URL != wantURL {
				t.Fatal(got)
			}
		})
	}
	var out bytes.Buffer
	failed := errors.New("browser unavailable")
	err := writeTicket(t.Context(), &out, planes.Result{Found: 1, Sessions: []planes.Session{{URL: link}}}, &yes, func(context.Context, string) error { return failed })
	if !errors.Is(err, failed) || !strings.Contains(out.String(), link) {
		t.Fatal(err, out.String())
	}
}
