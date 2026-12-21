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
            print(f"{model_name}: MAE = {scores["mae"]} minut, MAPE = {scores["mape"]}, RMSE = {scores["rmse"]}, R2 = {scores["r2"]}, R2_LOG = {scores["r2_log"]}, <= 30minut = {scores["within_30m"]}")
            print()

    print("---- group_kfold_5 ----")
    for model_name, levels in metrics["group_kfold_5"].items():
        p = levels["per_play"]
        c = levels["per_game_config"]
        print(f"{model_name}:")
        print(f"per_play: RMSE = {p["rmse"]}, MAE = {p["mae"]} minut, MAPE = {p["mape"]}, R2 = {p["r2"]}, R2_LOG = {p["r2_log"]}, <=30 minut = {p["within_30m"]}")
        print(f"per_game_config: RMSE = {c["rmse"]}, MAE={c["mae"]} minut, MAPE = {c["mape"]}, R2={c["r2"]}, R2_LOG = {c["r2_log"]}, <=30 minut = {c["within_30m"]}")
        cs = levels["per_game_config_folds_summary"]
        parts = [f"{k}={cs[k]['mean']}±{cs[k]['std']}" for k in ("mae", "rmse", "mape", "r2")]
        print("folds_summary (mean±std): " + ", ".join(parts))
        for (bucket_label, b) in levels["by_bucket"].items():
            print(f"bucket name: {bucket_label}, count = {b["count"]}, mae = {b["mae"]}, mape = {b["mape"]}, r2 = {b["r2"]}")
        print()

    print("---- temporal_holdout_2021 ----")
    temporal = metrics.get("temporal_holdout_2021")
    if temporal:
        print(f"split_info: {temporal["split_info"]}")
        for (model_name, scores) in temporal.items():
            if model_name == "split_info": continue
            else:
                print(f"model name: {model_name}, rmse = {scores["rmse"]}, mae = {scores["mae"]}, mape = {scores["mape"]}, r2 = {scores["r2"]}")

    print(f"conformal_q: {report["conformal_q"]}")
    print(f"conformal_coverage: {report["conformal_coverage"]}")

    print("\n---- outlier_trim_curve ----")
    for row in report["outlier_trim_curve"]:
        cfg = row["per_game_config"]
        print(f"trim={row['trim_fraction']}, dropped={row['dropped_games']}, games_left={row['games_remaining']}, plays_left={row['plays_remaining']} | cfg: MAE={cfg['mae']}, RMSE={cfg['rmse']}, MAPE={cfg['mape']}%, R2={cfg['r2']}")

    print("\n---- outlier_audit (top 10) ----")
    for item in report["outlier_audit"][:10]:
        print(f"ID={item['bgg_id']} | {item['game_title']} | box={item['base_time']}m, real_med={item['median_real_length']}m, ratio={item['median_ratio']}x, plays={item['plays_count']}")
    print("TESTOWE GRY")

    print("Lekka gra (Gwint): ", predict_duration(weight=2.1, base_time=25, players_count=4, new_players_ratio=0.5, text_heaviness=2))
    print("Ciężkie euro: ", predict_duration(weight=4.0, base_time=120, players_count=4, new_players_ratio=0.5, text_heaviness=3))
