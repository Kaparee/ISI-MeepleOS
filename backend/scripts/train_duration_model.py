from app.services.duration_model_service import train_and_save_duration_model, predict_duration

if __name__ == "__main__":
    report = train_and_save_duration_model()
    print(f"Zwycięzca: {report['model_name']}")
    print(f"Dane: {report['rows_count']} partii z {report['games_count']} gier")
    print(f"Plik: {report['artifact_path']}\n")

    metrics = report["metrics"]

    for split_name in ("random_80_20", "group_by_game"):
        print(f"---- {split_name} ----")
        for model_name, scores in metrics[split_name].items():
            print(f"{model_name}: MAE={scores["mae"]} minut, RMSE={scores["rmse"]}, R2={scores["r2"]}, <= 30minut = {scores["within_30m"]}")
            print()

    print("---- group_kfold_5 ----")
    for model_name, levels in metrics["group_kfold_5"].items():
        p = levels["per_play"]
        c = levels["per_game_config"]
        print(f"{model_name}:")
        print(f"per_play: MAE={p["mae"]} minut, R2={p["r2"]}, <=30 minut = {p["within_30m"]}")
        print(f"per_game_config: MAE={c["mae"]} minut, R2={c["r2"]}, <=30 minut = {c["within_30m"]}")
        print()

    print("TESTOWE GRY")

    print("Lekka gra (Gwint): ", predict_duration(weight=2.1, base_time=25, players_count=4, new_players_ratio=0.5, text_heaviness=2))
    print("Ciężkie euro: ", predict_duration(weight=4.0, base_time=120, players_count=4, new_players_ratio=0.5, text_heaviness=3))
