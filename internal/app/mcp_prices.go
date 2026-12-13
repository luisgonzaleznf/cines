package app

import (
	"context"
	"fmt"
	"slices"
	"strings"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/mugar123/cines/internal/planes"
	"github.com/mugar123/cines/internal/precios"
)

type priceInput struct {
	planes.Place
	Cinema  string `json:"cine,omitempty" jsonschema:"Fragmento del nombre del cine."`
	Cinemas []int  `json:"cines,omitempty" jsonschema:"IDs de cines cercanos. Se aplica también el filtro cine si se indica."`
	Date    string `json:"fecha,omitempty" jsonschema:"Hoy (por defecto), mañana o YYYY-MM-DD en el cine."`
}

type priceResult struct {
	Date     string          `json:"fecha"`
	Zone     string          `json:"zona"`
	Checked  string          `json:"consultado_en"`
	Currency string          `json:"moneda"`
	Source   string          `json:"fuente_cines"`
	Notices  []string        `json:"avisos"`
	Prices   []precios.Price `json:"precios"`
}

func (a App) registerPrices(srv *mcp.Server) {
	mcp.AddTool(srv, &mcp.Tool{
		Name:        "get_prices",
		Description: "Compara tarifas orientativas de adulto no socio en cines cercanos. Cobertura parcial de Renoir y Verdi Madrid. Muestra alternativas para festivos y no festivos. No confirma el precio de una sesión.",
		Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, q priceInput) (*mcp.CallToolResult, priceResult, error) {
		data, err := a.prices(ctx, q)
		return nil, data, err
	})
}

func (a App) prices(ctx context.Context, q priceInput) (priceResult, error) {
	var result priceResult
	name := planes.Key(q.Cinema)
	if q.Cinema != "" && name == "" {
		return result, fmt.Errorf("indica parte del nombre del cine")
	}
	if len(q.Cinemas) > 0 && slices.Min(q.Cinemas) <= 0 {
		return result, fmt.Errorf("usa IDs positivos en cines")
	}
	if _, err := planes.DayOf(q.Date, time.Now()); err != nil {
		return result, err
	}
	nearby, err := a.near(ctx, q.Place)
	if err != nil {
		return result, err
	}
	zone := q.Place.Zone(nearby.Cinemas)
	if a.Demo {
		zone = planes.Place{}.Zone(nearby.Cinemas)
	}
	now := time.Now().In(zone)
	date, err := planes.DayOf(q.Date, now)
	if err != nil {
		return result, err
	}
	day, err := time.Parse(time.DateOnly, date)
	if err != nil {
		return result, err
	}
	var selected []planes.Cinema
	for _, c := range nearby.Cinemas {
		if strings.Contains(planes.Key(c.Name), name) && (len(q.Cinemas) == 0 || slices.Contains(q.Cinemas, c.ID)) {
			selected = append(selected, c)
		}
	}
	result = priceResult{
		Date: date, Zone: zone.String(), Checked: now.Format(time.RFC3339), Currency: "EUR", Source: nearby.Source,
		Prices:  precios.Compare(ctx, selected, day.Weekday(), a.Demo),
		Notices: append(nearby.Notices, "Tarifas orientativas de adulto no socio, por importe ascendente si no es festivo. No se comprueba el calendario de festivos. Confirma el precio de la sesión en taquilla o en la web de compra."),
	}
	if a.Demo {
		result.Notices = append(result.Notices, "Cines y tarifas ficticios de demostración.")
	}
	if len(selected) == 0 {
		result.Notices = append(result.Notices, "Ningún cine cercano coincide con los filtros.")
	}
	return result, ctx.Err()
}
