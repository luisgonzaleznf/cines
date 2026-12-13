// Package app is the shared boundary for the CLI and the local MCP server.
package app

import (
	"context"
	"fmt"
	"os"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"github.com/mugar123/cines/internal/cartelera"
	"github.com/mugar123/cines/internal/google"
	"github.com/mugar123/cines/internal/perfil"
	"github.com/mugar123/cines/internal/planes"
)

type App struct {
	Store  perfil.Store
	Demo   bool
	notify func([]planes.Session) error
}

func (a App) place(p *planes.Place, cfg perfil.Config) error {
	if a.Demo {
		p.City = "Madrid"
		p.Coords = ""
	} else {
		if p.City == "" && p.Coords == "" {
			p.City = cfg.Place.City
			p.Coords = cfg.Place.Coords
		}
		if p.Radius == 0 {
			p.Radius = cfg.Place.Radius
		}
	}
	if err := p.Validate(); err != nil {
		return usageError{err}
	}
	return nil
}

func (a App) planner(ctx context.Context) (planes.Planner, func(), error) {
	p := planes.Planner{Now: time.Now(), Demo: a.Demo}
	if a.Demo {
		p.Source = cartelera.Demo{}
		return p, func() {}, nil
	}
	client, err := cartelera.Connect(ctx)
	if err != nil {
		return p, nil, err
	}
	p.Source = client
	p.Services = google.Client{Token: os.Getenv("CINES_GOOGLE_TOKEN"), MapsKey: os.Getenv("CINES_MAPS_KEY")}
	return p, client.Close, nil
}

func (a App) near(ctx context.Context, p planes.Place) (planes.Nearby, error) {
	var zero planes.Nearby
	cfg, err := a.Store.Config()
	if err != nil {
		return zero, err
	}
	if err = a.place(&p, cfg); err != nil {
		return zero, err
	}
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	planner, close, err := a.planner(ctx)
	if err != nil {
		return zero, err
	}
	defer close()
	return planner.Nearby(ctx, p)
}

func (a App) search(ctx context.Context, q planes.Query, alert bool) (planes.Result, error) {
	var zero planes.Result
	cfg, err := a.Store.Config()
	if err != nil {
		return zero, err
	}
	if err = a.place(&q.Place, cfg); err != nil {
		return zero, err
	}
	if a.Demo && q.Date == "" {
		q.Date = "mañana"
	}
	if err := q.ValidateFilters(); err != nil {
		return zero, usageError{err}
	}
	var list planes.Watchlist
	if q.Watch {
		list, err = perfil.Load(cfg.Export, cfg.Aliases)
		if err != nil {
			return zero, err
		}
	}
	if !a.Demo && q.Mode != "" && os.Getenv("CINES_MAPS_KEY") == "" {
		return zero, fmt.Errorf("falta CINES_MAPS_KEY para Google Routes. Puedes indicar --ida y --vuelta")
	}
	ctx, cancel := context.WithTimeout(ctx, 70*time.Second)
	defer cancel()
	planner, close, err := a.planner(ctx)
	if err != nil {
		return zero, err
	}
	defer close()
	planner.All = alert
	result, err := planner.Search(ctx, q, list)
	if err == nil && alert {
		err = a.Store.Deliver(q.Place, &result, a.Demo, q.Limit, a.notify)
	}
	return result, err
}

func (a App) Server() *mcp.Server {
	srv := mcp.NewServer(&mcp.Implementation{Name: "cines", Version: planes.Version}, nil)
	mcp.AddTool(srv, &mcp.Tool{
		Name: "cines_cerca", Description: "Busca cines en España por distancia. Usa la ubicación configurada si no se da otra. No supone acceso al GPS.",
		Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, p planes.Place) (*mcp.CallToolResult, planes.Nearby, error) {
		data, err := a.near(ctx, p)
		return nil, data, err
	})
	mcp.AddTool(srv, &mcp.Tool{
		Name: "buscar_sesiones", Description: "Planifica sesiones de cine en España. Indica una película o activa pendientes para cruzar con la exportación local de Letterboxd. Usa ocupado con la disponibilidad del calendario si ya la conoces. No actives modo ni agenda sin petición del usuario. Distingue horas estimadas y confirmadas. Nunca compra entradas.",
		Annotations: &mcp.ToolAnnotations{ReadOnlyHint: true},
	}, func(ctx context.Context, _ *mcp.CallToolRequest, q planes.Query) (*mcp.CallToolResult, planes.Result, error) {
		data, err := a.search(ctx, q, false)
		return nil, data, err
	})
	return srv
}
