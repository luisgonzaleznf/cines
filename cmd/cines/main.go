package main

import (
	"context"
	"os"
	"os/signal"

	"github.com/mugar123/cines/internal/app"
)

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	if err := app.Run(ctx, os.Args[1:], os.Stdout); err != nil {
		os.Exit(app.WriteError(os.Stderr, err))
	}
}
