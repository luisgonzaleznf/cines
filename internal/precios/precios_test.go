package precios

import (
	"io"
	"net/http"
	"strings"
	"testing"
	"time"

	"github.com/mugar123/cines/internal/planes"
)

// Synthetic fixtures deliberately use different rates for each column.
const table = `<h5>Precios para no socios</h5><table><tbody>
<tr><td></td><td>NOMBRE</td><td>VALIDEZ</td><td>TAQUILLA</td><td>PILLALAS.COM</td></tr>
<tr><td><br></td><td>Laboral<br></td><td>Martes y Jueves. No festivos<br></td><td>6.25 €</td><td>4.00 €</td></tr>
<tr><td></td><td>Fin de semana y festivos<br></td><td>Viernes, Sábado, Domingo y festivos</td><td>11.30 €</td><td>9.20 €</td></tr>
<tr><td></td><td>Día del espectador</td><td>Lunes y Miércoles no festivos</td><td>4.80 €</td><td>4.60 €</td></tr>
<tr><td><span class="badge">Grupo</span></td><td>Otra</td><td>Siempre</td><td>1.00 €</td><td>2.00 €</td></tr>
</tbody></table>`

const list = `<h2 class="title">Precio ordinario</h2><dl>
<div><dt>Lunes</dt><dd>6,10€</dd></div>
<div><dt>Martes a viernes</dt><dd>7,30€<span>*</span></dd><dd>4,00€ con carné</dd></div>
<div><dt>Sábados, domingos y festivos</dt><dd>12,10€<span>*</span></dd></div>
<div><dt>Matinales</dt><dd>3,10€</dd><dd>excepto los lunes</dd></div>
</dl>`

func TestWeekdayAndHoliday(t *testing.T) {
	for d, want := range []float64{11.3, 4.8, 6.25, 4.8, 6.25, 11.3, 11.3} {
		got := renoir(table, time.Weekday(d))
		if got.ordinary != want || got.holiday != 11.3 {
			t.Fatalf("Renoir %d: %+v", d, got)
		}
	}
	for d, want := range []float64{12.1, 6.1, 7.3, 7.3, 7.3, 7.3, 12.1} {
		got := verdi(list, time.Weekday(d))
		if got.ordinary != want || got.holiday != 12.1 {
			t.Fatalf("Verdi %d: %+v", d, got)
		}
	}
}

func TestUnexpectedTerms(t *testing.T) {
	for _, change := range [][2]string{{"no socios", "socios"}, {"TAQUILLA", "WEB"}, {"6.25 €", "6.25 USD"}, {"11.30 €", "desde 11.30 €"}, {"No festivos", "Solo socios"}, {"</table>", ""}} {
		bad := strings.Replace(table, change[0], change[1], 1)
		if got := renoir(bad, time.Tuesday); got != (rates{}) {
			t.Fatalf("%v: %+v", change, got)
		}
	}
	for _, change := range [][2]string{{"Precio ordinario", "Infantil"}, {"7,30€", "0,00€"}, {"Martes a viernes", "Martes a jueves"}, {"excepto los lunes", "todos los días"}} {
		bad := strings.Replace(list, change[0], change[1], 1)
		if got := verdi(bad, time.Friday); got != (rates{}) {
			t.Fatalf("%v: %+v", change, got)
		}
	}
}

type transport func(*http.Request) (*http.Response, error)

func (f transport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestCoverageAndOrdering(t *testing.T) {
	calls := map[string]int{}
	tr := transport(func(r *http.Request) (*http.Response, error) {
		url := r.URL.String()
		calls[url]++
		body := table
		if url == verdiMadrid {
			body = list
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(strings.NewReader(body))}, nil
	})
	cs := []planes.Cinema{
		{City: "Barcelona", ID: 16988767}, {City: "Madrid", ID: 999},
		{City: "Madrid", ID: 16988770}, {City: "Madrid", ID: 16988769},
		{City: "Madrid", ID: 16988767}, {City: "Madrid", ID: 16988768},
		{City: "Barcelona", ID: 16750119},
	}
	got := compare(t.Context(), cs, time.Tuesday, false, tr)
	if len(calls) != 3 || calls[verdiMadrid] != 1 || calls[renoirMadrid] != 1 || calls[renoirBarcelona] != 1 {
		t.Fatal(calls)
	}
	if len(got) != 7 || got[0].ID != 16988769 || got[3].Source != renoirBarcelona || got[4].Rate != 7.3 || got[5].Rate != 0 || got[6].Source != "" {
		t.Fatal(got)
	}
	clear(calls)
	got = compare(t.Context(), cs, time.Tuesday, true, tr)
	if len(calls) != 0 || !strings.Contains(got[0].Conditions, "ficticia") {
		t.Fatal(calls, got)
	}
}

func TestFailureCachedAndNoRedirect(t *testing.T) {
	cs := []planes.Cinema{{City: "Madrid", ID: 16988768}, {City: "Madrid", ID: 16988769}}
	for _, status := range []int{200, 302, 503} {
		calls := 0
		tr := transport(func(r *http.Request) (*http.Response, error) {
			calls++
			if r.URL.String() != renoirMadrid {
				t.Fatalf("redirección a %s", r.URL)
			}
			body := table
			if status == 200 {
				body += strings.Repeat("x", maxPage)
			}
			return &http.Response{StatusCode: status, Body: io.NopCloser(strings.NewReader(body)), Header: http.Header{"Location": {"https://example.invalid/"}}}, nil
		})
		got := compare(t.Context(), cs, time.Wednesday, false, tr)
		if calls != 1 || len(got) != 2 || got[0].Rate != 0 || got[1].Holiday != 0 || !strings.Contains(got[1].Conditions, "Sin dato") {
			t.Fatal(calls, got)
		}
	}
}
