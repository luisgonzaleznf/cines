package planes

type titleYear struct {
	title string
	year  int
}

// Matcher compares one session at a time. Use MatchListings when a full
// schedule is available so that collisions between provider IDs are visible.
func (w Watchlist) Matcher() func(Listing) bool {
	return w.MatchListings(nil)
}

// MatchListings indexes local names and checks the whole schedule before
// returning a decision for any session. An explicit provider ID overrides
// titles and years for that row, including when a release year is missing.
func (w Watchlist) MatchListings(shows []Listing) func(Listing) bool {
	const ambiguous = -1
	confirmed := make(map[int]bool)
	rows := make(map[titleYear]int)
	add := func(title string, year, row int) {
		key := titleYear{Key(title), year}
		if year <= 0 || key.title == "" {
			return
		}
		if previous, ok := rows[key]; ok && previous != row {
			rows[key] = ambiguous
		} else {
			rows[key] = row
		}
	}
	for i, film := range w.Films {
		if film.CarteleraID > 0 {
			confirmed[film.CarteleraID] = true
			continue
		}
		add(film.Name, film.Year, i)
		add(film.ExportName, film.ExportYear, i)
	}

	// All recognized names on a listing must point to the same CSV row.
	lookup := func(show Listing) int {
		row := ambiguous
		for _, title := range []string{show.Title, show.Original} {
			i, ok := rows[titleYear{Key(title), show.Year}]
			if !ok {
				continue
			}
			if i == ambiguous || (row != ambiguous && row != i) {
				return ambiguous
			}
			row = i
		}
		return row
	}

	// Repeated screenings are normal. Distinct IDs for one watchlist row
	// are not safe to alert on, even when they matched different aliases.
	ids := make(map[int]int)
	for _, show := range shows {
		if show.FilmID <= 0 {
			continue
		}
		if row := lookup(show); row != ambiguous {
			if prev, ok := ids[row]; ok && prev != show.FilmID {
				ids[row] = ambiguous
			} else {
				ids[row] = show.FilmID
			}
		}
	}
	return func(show Listing) bool {
		if confirmed[show.FilmID] {
			return true
		}
		row := lookup(show)
		return row != ambiguous && ids[row] != ambiguous
	}
}
