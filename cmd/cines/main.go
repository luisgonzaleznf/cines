package main

import (
	"context"
	"fmt"
	"os"
	"os/signal"

	"github.com/mugar123/cines/internal/app"
)

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	if err := app.Run(ctx, os.Args[1:], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "cines ·", err)
		os.Exit(1)
	}
}
