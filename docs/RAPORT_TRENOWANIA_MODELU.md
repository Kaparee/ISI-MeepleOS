```text
Zwycięzca: random_forest
Dane: 64681 partii z 70 gier
Plik: D:\GitHub\ISI-MeepleOS\backend\app\artifacts\duration_model.joblib

---- random_80_20 ----
box_time_baseline: MAE=38.33 minut, RMSE=58.86, R2=0.6167, <=30minut=0.5934

ridge: MAE=34.23 minut, RMSE=51.83, R2=0.7028, <=30minut=0.5993

random_forest: MAE=30.14 minut, RMSE=47.06, R2=0.755, <=30minut=0.656

hist_gradient_boosting_log: MAE=30.08 minut, RMSE=48.02, R2=0.7449, <=30minut=0.6622

---- group_by_game ----
box_time_baseline: MAE=37.25 minut, RMSE=65.84, R2=0.5824, <=30minut=0.659

ridge: MAE=35.29 minut, RMSE=58.9, R2=0.6659, <=30minut=0.6221

random_forest: MAE=33.64 minut, RMSE=53.35, R2=0.7258, <=30minut=0.6252

hist_gradient_boosting_log: MAE=32.31 minut, RMSE=54.75, R2=0.7113, <=30minut=0.6678

---- group_kfold_5 ----
box_time_baseline:
per_play: MAE=38.63 minut, R2=0.6144, <=30minut=0.5942
per_game_config: MAE=26.28 minut, R2=0.7745, <=30minut=0.7

ridge:
per_play: MAE=36.37 minut, R2=0.6389, <=30minut=0.586
per_game_config: MAE=21.09 minut, R2=0.8369, <=30minut=0.8154

random_forest:
per_play: MAE=35.1 minut, R2=0.6823, <=30minut=0.5951
per_game_config: MAE=18.13 minut, R2=0.89, <=30minut=0.8192

hist_gradient_boosting_log:
per_play: MAE=34.11 minut, R2=0.6746, <=30minut=0.6227
per_game_config: MAE=18.64 minut, R2=0.8753, <=30minut=0.8269

TESTOWE GRY
Lekka gra (Gwint):  {'predicted_duration_minutes': 41, 'base_time': 25, 'delta_minutes': 16, 'predicted_ratio': 1.64, 'will_extend': True}
Ciężkie euro:  {'predicted_duration_minutes': 153, 'base_time': 120, 'delta_minutes': 33, 'predicted_ratio': 1.27, 'will_extend': True}
```