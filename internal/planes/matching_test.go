package planes

import "testing"

func TestListingAmbiguity(t *testing.T) {
	list := Watchlist{Films: []Film{
		{Name: "Puerto frío", Year: 2026, ExportName: "Cold Harbour", ExportYear: 2025},
		{Name: "Río", Year: 2026},
	}}
	first := Listing{Title: "Puerto frío", Year: 2026, FilmID: 10}
	repeat := Listing{Original: "Cold Harbour", Year: 2025, FilmID: 10, CinemaID: 3}
	if match := list.MatchListings([]Listing{first, repeat}); !match(first) || !match(repeat) {
		t.Fatal("blocked repeated screening")
	}
	for _, second := range []Listing{{Title: "Puerto frío", Year: 2026, FilmID: 11}, {Original: "Cold Harbour", Year: 2025, FilmID: 11}} {
		match := list.MatchListings([]Listing{first, repeat, second})
		if match(first) || match(repeat) || match(second) {
			t.Fatal("accepted conflicting IDs")
		}
	}
	if list.Matcher()(Listing{Title: "Puerto frío", Original: "Río", Year: 2026}) {
		t.Fatal("accepted conflicting names")
	}
	list.Films[0].CarteleraID = 10
	other := first
	other.FilmID = 11
	match := list.MatchListings([]Listing{first, other})
	if !match(first) || match(other) {
		t.Fatal("ID override ignored")
	}
}

func TestSearchChecksHomonymsBeforeFiltering(t *testing.T) {
	p, source, q := example()
	q.Watch, q.Format = true, "VOSE"
	p.All = true
	other := source.listings[0]
	other.FilmID, other.Version = 11, "Doblada"
	source.listings = append(source.listings, other)
	list := Watchlist{Films: []Film{{Name: "Orbit", Year: 2026}}}
	got, err := p.Search(t.Context(), q, list)
	if err != nil || len(got.Sessions) != 0 {
		t.Fatal(got, err)
	}
	list.Films[0].CarteleraID = 10
	got, err = p.Search(t.Context(), q, list)
	if err != nil || len(got.Sessions) != 1 || got.Sessions[0].ID != 10 {
		t.Fatal(got, err)
	}
}
