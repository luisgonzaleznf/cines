package planes

import (
	"context"
	"errors"
	"fmt"
	"testing"
	"time"
)

type sample struct {
	cinemas  []Cinema
	listings []Listing
	titles   []string
	fail     bool
}

func (s *sample) Nearby(context.Context, Place) ([]Cinema, error) { return s.cinemas, nil }

func (s *sample) Listings(_ context.Context, city, day, title string, _ bool) ([]Listing, error) {
	s.titles = append(s.titles, title)
	if s.fail {
		return nil, errors.New("caída")
	}
	return s.listings, nil
}

func example() (Planner, *sample, Query) {
	s := &sample{
		cinemas:  []Cinema{{ID: 1, Name: "Alameda", City: "Madrid", Postcode: "28001", KM: 1.55}, {ID: 2, Name: "Palacio", City: "Madrid", KM: 3}},
		listings: []Listing{{FilmID: 10, CinemaID: 1, Title: "Órbita", Original: "Orbit", Year: 2026, Minutes: 108, Date: "2026-12-13", Hour: "20:30:00", Version: "VOSE · IMAX"}},
	}
	return Planner{Source: s, Now: time.Date(2026, 12, 13, 16, 0, 0, 0, time.UTC)}, s, Query{Place: Place{City: "Madrid", Radius: 2}, Out: 15, Back: 20}
}

func TestWindows(t *testing.T) {
	for _, tt := range []struct {
		name, busy, deadline string
		ok                   bool
	}{
		{"salida coincide con fin", "18:00-20:15", "22:53", true},
		{"ocupado a la ida", "20:00-20:16", "", false},
		{"ocupado a la vuelta", "22:50-23:10", "", false},
		{"reserva al volver", "22:53-23:30", "", true},
		{"evento en UTC", "2026-12-13T21:40:00Z/2026-12-13T22:00:00Z", "", false},
		{"vuelta tarde", "", "22:52", false},
		{"anochece", "22:40-00:30", "", false},
	} {
		t.Run(tt.name, func(t *testing.T) {
			p, _, q := example()
			if tt.busy != "" {
				q.Busy = []string{tt.busy}
			}
			q.Deadline = tt.deadline
			got, err := p.Search(t.Context(), q, Watchlist{})
			if err != nil || len(got.Sessions) != map[bool]int{true: 1, false: 0}[tt.ok] {
				t.Fatalf("%+v %v", got, err)
			}
			if tt.ok {
				v := got.Sessions[0]
				if v.Leave != "2026-12-13T20:15:00+01:00" || v.End != "2026-12-13T22:33:00+01:00" || v.Return != "2026-12-13T22:53:00+01:00" {
					t.Fatal(v)
				}
			}
		})
	}
}

func TestWatchlistNeverSent(t *testing.T) {
	p, s, q := example()
	q.Watch = true
	q.Format = "vose,IMAX"
	s.listings = append(s.listings, s.listings[0])
	got, err := p.Search(t.Context(), q, Watchlist{Films: []Film{{Name: "ORBIT", Year: 2026}}})
	if err != nil || len(got.Sessions) != 1 || len(s.titles) != 1 || s.titles[0] != "" {
		t.Fatal(got, err, s.titles)
	}
	got, err = p.Search(t.Context(), q, Watchlist{Films: []Film{{Name: "Órbita", Year: 1999}}})
	if err != nil || got.Found != 0 {
		t.Fatal(got, err)
	}
}

func TestFilters(t *testing.T) {
	for _, tt := range []struct {
		version, format string
		ok              bool
	}{
		{"VOSE 4DX", "vose,4dx", true}, {"V.O.S.E.", "VOSE", true}, {"VO", "VOSE", false}, {"", "doblada", false},
		{"Dolby Atmos", "dolby", true}, {"IMAX 3D", "imax,4dx", false}, {"", "IMAX", false},
	} {
		tags, err := CheckFormat(tt.format)
		if err != nil || hasTags(tt.version, tags) != tt.ok {
			t.Fatal(tt)
		}
	}
	if _, err := CheckFormat("inventado"); err == nil {
		t.Fatal("formato no admitido")
	}
}

func TestUnknownDurationAndPast(t *testing.T) {
	p, s, q := example()
	s.listings[0].Minutes = 0
	got, err := p.Search(t.Context(), q, Watchlist{})
	if err != nil || len(got.Sessions) != 1 || got.Sessions[0].End != "" {
		t.Fatal(got, err)
	}
	q.Deadline = "23:45"
	got, err = p.Search(t.Context(), q, Watchlist{})
	if err != nil || got.Found != 0 {
		t.Fatal(got, err)
	}
	p.Now = time.Date(2026, 12, 13, 19, 16, 0, 0, time.UTC)
	s.listings[0].Minutes = 90
	got, err = p.Search(t.Context(), q, Watchlist{})
	if err != nil || got.Found != 0 {
		t.Fatal(got, err)
	}
}

func TestMidnightCanary(t *testing.T) {
	p, s, q := example()
	s.cinemas[0].Postcode = "35001"
	s.listings[0].Hour = "23:45"
	q.Deadline = "2026-12-14T02:08"
	got, err := p.Search(t.Context(), q, Watchlist{})
	if err != nil || got.Zone != "Atlantic/Canary" || got.Found != 1 || got.Sessions[0].Return != "2026-12-14T02:08:00Z" {
		t.Fatal(got, err)
	}
}

func TestInvalidInput(t *testing.T) {
	for _, p := range []Place{{}, {Coords: "NaN,0"}, {Coords: "40,190"}, {City: "Madrid", Coords: "40,0"}, {City: "Madrid", Radius: -5}} {
		if p.Validate() == nil {
			t.Fatal(p)
		}
	}
	now := time.Now()
	for _, q := range []Query{{Busy: []string{"12:00-12:00"}}, {Deadline: "25:30"}, {Date: "2026-02-29"}, {Mode: "pie"}, {Out: -1}, {From: "21:00", To: "20:00"}} {
		if _, err := q.constraints(now); err == nil {
			t.Fatal(q)
		}
	}
	zone, _ := time.LoadLocation("Europe/Madrid")
	for _, day := range []string{"2026-10-25", "2026-03-29"} {
		if _, err := parseLocal(day, "02:30", zone); err == nil {
			t.Fatal(day)
		}
	}
}

func TestErrorsAreNotEmpty(t *testing.T) {
	p, s, q := example()
	s.fail = true
	if _, err := p.Search(t.Context(), q, Watchlist{}); err == nil {
		t.Fatal("caída tratada como cero sesiones")
	}
}

type fakeServices struct{ calls int }

func (f *fakeServices) FreeBusy(_ context.Context, _, _ time.Time) ([]Interval, error) {
	start := time.Date(2026, 12, 13, 19, 0, 0, 0, time.UTC)
	return []Interval{{Start: start, End: start.Add(15 * time.Minute)}}, nil
}

func (f *fakeServices) Travel(context.Context, Place, Cinema, string, time.Time, time.Time) (Trip, error) {
	f.calls++
	return Trip{Out: 20, Back: 10}, nil
}

func TestLimitRouteCostAndCalendar(t *testing.T) {
	p, s, q := example()
	services := &fakeServices{}
	p.Services = services
	q.Place = Place{Coords: "40.4168,-3.7038"}
	q.Mode = "pie"
	q.Back = 0
	q.Out = 0
	q.Calendar = true
	for n := 1; n <= 7; n++ {
		x := s.listings[0]
		x.Hour = fmt.Sprintf("21:%02d", n)
		s.listings = append(s.listings, x)
	}
	got, err := p.Search(t.Context(), q, Watchlist{})
	if err != nil || services.calls != 5 || got.Found != 4 {
		t.Fatal(got, err, services.calls)
	}
}
