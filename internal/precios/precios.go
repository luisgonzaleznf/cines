// Package precios compares public, non-member adult rates, never checkout prices.
package precios

import (
	"cmp"
	"context"
	"io"
	"net/http"
	"slices"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

const (
	renoirMadrid    = "https://www.cinesrenoir.com/precios/madrid/"
	renoirBarcelona = "https://www.cinesrenoir.com/precios/barcelona/"
	verdiMadrid     = "https://madrid.cines-verdi.com/precios"
	maxPage         = 512 << 10
)

type Price struct {
	ID         int     `json:"cine_id"`
	Cinema     string  `json:"cine"`
	City       string  `json:"ciudad"`
	KM         float64 `json:"km"`
	Rate       float64 `json:"euros_no_festivo,omitempty"`
	Holiday    float64 `json:"euros_festivo,omitempty"`
	Conditions string  `json:"condiciones"`
	Source     string  `json:"fuente,omitempty"`
}

func source(c planes.Cinema) string {
	switch planes.Key(c.City) {
	case "madrid":
		switch c.ID {
		case 16988767, 16988768, 16988769:
			return renoirMadrid
		case 16988770:
			return verdiMadrid
		}
	case "barcelona":
		if c.ID == 16750119 {
			return renoirBarcelona
		}
	}
	return ""
}

type rates struct {
	ordinary, holiday float64
	conditions        string
}

func Compare(ctx context.Context, cinemas []planes.Cinema, weekday time.Weekday, demo bool) []Price {
	return compare(ctx, cinemas, weekday, demo, nil)
}

func compare(ctx context.Context, cinemas []planes.Cinema, weekday time.Weekday, demo bool, transport http.RoundTripper) []Price {
	client := &http.Client{
		Transport:     transport,
		Timeout:       6 * time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	result := make([]Price, 0, len(cinemas))
	// Cache failures too, and only for this request.
	pages := map[string]rates{}
	for _, c := range cinemas {
		p := Price{ID: c.ID, Cinema: c.Name, City: c.City, KM: c.KM}
		url := source(c)
		switch {
		case demo:
			p.Rate = 8
			if c.ID == 2 {
				p.Rate = 7.5
			}
			p.Holiday = p.Rate + 1
			p.Conditions = "Tarifa ficticia de demostración."
		case url == "":
			p.Conditions = "Sin dato. No hay una fuente de tarifas verificada para este cine."
		default:
			p.Source = url
			r, ok := pages[url]
			if !ok {
				r = fetch(ctx, client, url, weekday)
				pages[url] = r
			}
			if r.ordinary > 0 && r.holiday > 0 {
				p.Rate, p.Holiday, p.Conditions = r.ordinary, r.holiday, r.conditions
			} else {
				p.Conditions = "Sin dato. No se pudo consultar o validar la tarifa publicada."
			}
		}
		result = append(result, p)
	}
	// Preserve the nearby list's distance order for ties and absent data.
	slices.SortStableFunc(result, func(a, b Price) int {
		if a.Rate == 0 || b.Rate == 0 {
			return cmp.Compare(b.Rate, a.Rate)
		}
		return cmp.Compare(a.Rate, b.Rate)
	})
	return result
}

func fetch(ctx context.Context, client *http.Client, url string, weekday time.Weekday) rates {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return rates{}
	}
	req.Header.Set("User-Agent", "CINES/"+planes.Version+" (+https://github.com/mugar123/cines)")
	req.Header.Set("Accept", "text/html")
	res, err := client.Do(req)
	if err != nil {
		return rates{}
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		return rates{}
	}
	page, err := io.ReadAll(io.LimitReader(res.Body, maxPage+1))
	if err != nil || len(page) > maxPage {
		return rates{}
	}
	if url == verdiMadrid {
		return verdi(string(page), weekday)
	}
	return renoir(string(page), weekday)
}
