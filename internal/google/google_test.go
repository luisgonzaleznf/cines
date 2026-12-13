package google

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strings"
	"testing"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

type roundtrip func(*http.Request) (*http.Response, error)

func (f roundtrip) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func response(body string) (*http.Response, error) {
	return &http.Response{StatusCode: 200, Body: io.NopCloser(strings.NewReader(body)), Header: make(http.Header)}, nil
}

func TestCalendar(t *testing.T) {
	for _, test := range []struct {
		body string
		ok   bool
	}{
		{`{"calendars":{"primary":{"busy":[{"start":"2026-12-13T21:00:00Z","end":"2026-12-13T21:55:00Z"}]}}}`, true},
		{`{"calendars":{"primary":{"busy":[]}}}`, true},
		{`{"calendars":{"primary":{"errors":[{"reason":"forbidden"}],"busy":[]}}}`, false},
		{`{"calendars":{}}`, false},
	} {
		c := Client{Token: "test", Transport: roundtrip(func(r *http.Request) (*http.Response, error) {
			if r.URL.String() != calendarURL || r.Header.Get("Authorization") != "Bearer test" || r.Header.Get("X-Goog-Api-Key") != "" {
				t.Fatal("cabeceras incorrectas")
			}
			return response(test.body)
		})}
		busy, err := c.FreeBusy(t.Context(), time.Now(), time.Now().Add(time.Hour))
		if (err == nil) != test.ok {
			t.Fatal(test.body, err)
		}
		if strings.Contains(test.body, "21:55") && (len(busy) != 1 || busy[0].End.Sub(busy[0].Start) != 55*time.Minute) {
			t.Fatal(busy)
		}
	}
}

func TestWalkAndDrive(t *testing.T) {
	for mode, code := range map[string]string{"pie": "WALK", "coche": "DRIVE"} {
		calls := 0
		c := Client{MapsKey: "test", Transport: roundtrip(func(r *http.Request) (*http.Response, error) {
			if r.URL.String() != routesURL || r.Header.Get("X-Goog-Api-Key") != "test" || r.Header.Get("Authorization") != "" {
				t.Fatal("cabeceras incorrectas")
			}
			var req map[string]any
			if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
				t.Fatal(err)
			}
			if req["travelMode"] != code || req["arrivalTime"] != nil {
				t.Fatal(req)
			}
			if (req["origin"].(map[string]any)["address"] != nil) != (calls == 1) {
				t.Fatal("no invierte el trayecto")
			}
			calls++
			return response(`{"routes":[{"duration":"601s"}]}`)
		})}
		trip, err := c.Travel(t.Context(), planes.Place{Coords: "40.4168,-3.7038"}, planes.Cinema{Name: "Alameda", City: "Madrid"}, mode, time.Now(), time.Now().Add(time.Hour))
		if err != nil || trip.Out != 11 || trip.Back != 11 || calls != 2 {
			t.Fatal(trip, err)
		}
	}
}

func TestTransitIncludesWaitAndWalk(t *testing.T) {
	start := time.Date(2026, 12, 13, 19, 0, 0, 0, time.UTC)
	c := Client{MapsKey: "test", Transport: roundtrip(func(r *http.Request) (*http.Response, error) {
		var req map[string]any
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			t.Fatal(err)
		}
		from, to := "18:40", "18:55"
		if req["arrivalTime"] == nil {
			if req["departureTime"] != "2026-12-13T21:00:00Z" {
				t.Fatal(req)
			}
			from, to = "21:10", "21:25"
		}
		return response(fmt.Sprintf(`{"routes":[{"legs":[{"steps":[{"staticDuration":"180s"},{"transitDetails":{"stopDetails":{"departureTime":"2026-12-13T%s:00Z","arrivalTime":"2026-12-13T%s:00Z"}}},{"staticDuration":"120s"}]}]}]}`, from, to))
	})}
	trip, err := c.Travel(t.Context(), planes.Place{Coords: "40.4168,-3.7038"}, planes.Cinema{Name: "Alameda", City: "Madrid"}, "transporte", start, start.Add(2*time.Hour))
	if err != nil || trip.Out != 23 || trip.Back != 27 {
		t.Fatal(trip, err)
	}
}
