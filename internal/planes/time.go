package planes

import (
	"fmt"
	"strings"
	"time"
)

// DayOf resolves a relative date in the cinema’s time zone.
func DayOf(s string, now time.Time) (string, error) {
	switch Key(s) {
	case "hoy", "today":
		return now.Format(time.DateOnly), nil
	case "manana", "tomorrow":
		return now.AddDate(0, 0, 1).Format(time.DateOnly), nil
	}
	if s == "" {
		return now.Format(time.DateOnly), nil
	}
	if _, err := time.Parse(time.DateOnly, s); err != nil {
		return "", fmt.Errorf("usa hoy, mañana o YYYY-MM-DD")
	}
	return s, nil
}

func ParseLocal(day, clock string, zone *time.Location) (time.Time, error) {
	if len(clock) == 5 {
		clock += ":00"
	}
	date := day + "T" + clock
	const layout = "2006-01-02T15:04:05"
	t, err := time.ParseInLocation(layout, date, zone)
	if err != nil || t.Format(layout) != date {
		return time.Time{}, fmt.Errorf("hora local no válida %q en %s", date, zone)
	}
	// Do not guess which instance of the repeated hour the cinema means.
	for _, delta := range []time.Duration{time.Hour, -time.Hour} {
		if t.Add(delta).Format(layout) == date {
			return time.Time{}, fmt.Errorf("hora ambigua por cambio de horario %q", date)
		}
	}
	return t, nil
}

func occupied(raw, day string, zone *time.Location) (Interval, error) {
	var start, end time.Time
	var a, b error
	if x, y, ok := strings.Cut(raw, "/"); ok {
		start, a = time.Parse(time.RFC3339, x)
		end, b = time.Parse(time.RFC3339, y)
	} else if x, y, ok := strings.Cut(raw, "-"); ok {
		start, a = ParseLocal(day, x, zone)
		end, b = ParseLocal(day, y, zone)
		if end.Before(start) {
			end = end.AddDate(0, 0, 1)
		}
	}
	if a != nil || b != nil || !end.After(start) {
		return Interval{}, fmt.Errorf("intervalo ocupado no válido. Usa HH:MM-HH:MM o RFC3339/RFC3339")
	}
	return Interval{start, end}, nil
}

type constraints struct {
	day                string
	from, to, deadline time.Time
	busy               []Interval
	tags               []string
	extra              int
}

// ValidateFilters checks syntax before making any network requests.
// Search resolves the time zone and checks local DST transitions later.
func (q Query) ValidateFilters() error {
	_, err := q.constraints(time.Now().UTC())
	return err
}

func (q Query) constraints(now time.Time) (constraints, error) {
	c := constraints{extra: 15}
	loc := now.Location()
	var err error
	c.day, err = DayOf(q.Date, now)
	if err != nil {
		return c, err
	}
	if q.Extra != nil {
		c.extra = *q.Extra
	}
	if c.extra < 0 || c.extra > 180 || q.Out < 0 || q.Out > 600 || q.Back < 0 || q.Back > 600 {
		return c, fmt.Errorf("margen de 0 a 180 min y trayectos de 0 a 600 min")
	}
	if q.Limit < 0 || q.Limit > 100 {
		return c, fmt.Errorf("límite de 1 a 100")
	}
	if q.Mode != "" {
		if q.Mode != "pie" && q.Mode != "coche" && q.Mode != "transporte" {
			return c, fmt.Errorf("usa pie, coche o transporte")
		}
		if q.Coords == "" || q.Out != 0 || q.Back != 0 {
			return c, fmt.Errorf("--modo requiere --coords y es incompatible con --ida o --vuelta")
		}
	}
	if q.Film != "" && (q.Watch || q.Releases) {
		return c, fmt.Errorf("consulta la película por separado o usa el listado de pendientes o estrenos")
	}
	if c.tags, err = CheckFormat(q.Format); err != nil {
		return c, err
	}
	if q.From != "" {
		if c.from, err = ParseLocal(c.day, q.From, loc); err != nil {
			return c, err
		}
	}
	if q.To != "" {
		if c.to, err = ParseLocal(c.day, q.To, loc); err != nil {
			return c, err
		}
	}
	if !c.to.IsZero() && c.to.Before(c.from) {
		return c, fmt.Errorf("--hasta debe ser posterior o igual a --desde el mismo día")
	}
	if q.Deadline != "" {
		date, clock, ok := strings.Cut(q.Deadline, "T")
		if !ok {
			date, clock = c.day, q.Deadline
		}
		if c.deadline, err = ParseLocal(date, clock, loc); err != nil {
			return c, err
		}
	}
	for _, raw := range q.Busy {
		x, err := occupied(raw, c.day, loc)
		if err != nil {
			return c, err
		}
		c.busy = append(c.busy, x)
	}
	return c, nil
}

func (c constraints) fits(now, leave, back time.Time) bool {
	if leave.Before(now) {
		return false
	}
	if !c.deadline.IsZero() && back.After(c.deadline) {
		return false
	}
	for _, b := range c.busy {
		if leave.Before(b.End) && back.After(b.Start) {
			return false
		}
	}
	return true
}

func shift(t time.Time, min int) time.Time { return t.Add(time.Duration(min) * time.Minute) }

func stamp(t time.Time) string {
	if t.IsZero() {
		return ""
	}
	return t.Format(time.RFC3339)
}
