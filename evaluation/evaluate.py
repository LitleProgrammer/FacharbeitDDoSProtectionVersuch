#!/usr/bin/env python3
"""
evaluate_detectors.py
Full evaluation + many plots (time series, IF scores, confusion matrices, PR/ROC,
histogram of scores, cumulative detection curves, correlation heatmap, scatter).
Automatically adapts to any sampling interval (e.g., 0.5s per row).
"""

import argparse, os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    precision_score, recall_score, f1_score,
    confusion_matrix, ConfusionMatrixDisplay,
    precision_recall_curve, roc_curve, auc
)

sns.set(style="whitegrid")

# ==========================================================
# Input / helper
# ==========================================================
def read_inputs(traffic_fn, attacks_fn):
    df = pd.read_csv(traffic_fn, parse_dates=['timestamp'])
    # ensure expected cols exist
    for col in ['requests_per_s','error_rate','avg_latency_ms',
                'accepted_conn_per_s','socket_error_per_s',
                'active_sockets','unique_src_ips']:
        if col not in df.columns:
            df[col] = 0
    attacks = pd.read_csv(attacks_fn, parse_dates=['timestamp'])
    starts = attacks[attacks['event']=='start']['timestamp'].tolist()
    ends = attacks[attacks['event']=='end']['timestamp'].tolist()
    intervals = [(s,e) for s,e in zip(starts, ends)]
    # normalize timestamps to naive (no tz)
    df['timestamp'] = pd.to_datetime(df['timestamp'], utc=True).dt.tz_localize(None)
    intervals = [(pd.to_datetime(s, utc=True).tz_localize(None),
                  pd.to_datetime(e, utc=True).tz_localize(None)) for s,e in intervals]
    return df, intervals


def label_windows(df, intervals):
    ts = pd.to_datetime(df['timestamp'])
    label = np.zeros(len(df), dtype=int)
    for s,e in intervals:
        mask = (ts >= s) & (ts <= e)
        label = np.logical_or(label, mask)
    df['label'] = label.astype(int)
    return df

# ==========================================================
# Detectors
# ==========================================================
def threshold_detector(df, baseline_points=60, feature='requests_per_s', quantile=0.95):
    baseline = df[feature].iloc[:baseline_points]
    T = baseline.quantile(quantile)
    preds = (df[feature] > T).astype(int)
    return preds.values, T


def train_if(df, baseline_points=60, features=None, target_fp_rate=0.01, random_state=42):
    if features is None:
        features = ['requests_per_s','accepted_conn_per_s','active_sockets','avg_latency_ms']
    for f in features:
        if f not in df.columns:
            df[f] = 0
    X = df[features].fillna(0).astype(float).values
    X_train = X[:baseline_points]
    clf = IsolationForest(random_state=random_state, contamination='auto')
    clf.fit(X_train)
    scores = clf.decision_function(X)  # higher = more normal
    preds_raw = (clf.predict(X) == -1).astype(int)
    base_scores = scores[:baseline_points]
    thr = np.percentile(base_scores, 100.0 * target_fp_rate)
    preds_calibrated = (scores < thr).astype(int)
    return preds_raw, preds_calibrated, scores, thr, features, clf

# ==========================================================
# Metrics / delays
# ==========================================================
def compute_metrics(y_true, y_pred):
    return precision_score(y_true, y_pred, zero_division=0), \
           recall_score(y_true, y_pred, zero_division=0), \
           f1_score(y_true, y_pred, zero_division=0)


def detection_delay_per_interval(df, preds, intervals):
    ts = pd.to_datetime(df['timestamp'])
    delays = []
    for s,e in intervals:
        mask = (ts >= s) & (ts <= e)
        idxs = np.where(mask)[0]
        if len(idxs) == 0:
            delays.append(None)
            continue
        start_idx = idxs[0]
        detected_idx = None
        for i in range(start_idx, len(preds)):
            if preds[i] == 1:
                detected_idx = i
                break
        if detected_idx is None:
            delays.append(None)
        else:
            delays.append(max(0.0, (ts.iloc[detected_idx] - s).total_seconds()))
    return delays

# ==========================================================
# Plots
# ==========================================================
def plot_time_series(df, intervals, preds_thresh, preds_if, out_file):
    ts = pd.to_datetime(df['timestamp'])
    plt.figure(figsize=(14,6))
    plt.plot(ts, df['requests_per_s'], label='Anfragen/s', color='tab:blue', linewidth=1.2)
    plt.plot(ts, df['accepted_conn_per_s'], label='angenommene Verbindungen/s', color='tab:purple', linewidth=1.0)
    plt.plot(ts, df['active_sockets'], label='Aktive Sockets', color='tab:green', linewidth=1.0)
    thresh_idx = np.where(preds_thresh==1)[0]
    if_idx = np.where(preds_if==1)[0]
    plt.scatter(ts.iloc[thresh_idx], df['requests_per_s'].iloc[thresh_idx],
                color='red', alpha=0.7, s=70, label='Grenzwert erkannt', edgecolors='k', zorder=5)
    plt.scatter(ts.iloc[if_idx], df['requests_per_s'].iloc[if_idx],
                color='orange', alpha=0.7, s=70, label='IF erkannt', edgecolors='k', zorder=6)
    for s,e in intervals:
        plt.axvspan(s, e, color='grey', alpha=0.25)
    plt.xlabel('Zeit'); plt.ylabel('Anfragen / Verbindungen / Sockets')
    plt.title('Netzwerkverkehr (grau = Intervalle der Angriffe)')
    plt.legend(loc='upper left')
    plt.grid(True, linestyle='--', alpha=0.4)
    plt.tight_layout()
    plt.savefig(out_file, dpi=200)
    plt.close()


def plot_if_scores(df, scores, out_file):
    ts = pd.to_datetime(df['timestamp'])
    plt.figure(figsize=(14,4))
    plt.plot(ts, scores, label='IF Entscheidungsfunktion (größer = normaler)', color='tab:purple')
    baseline_len = max(1, len(scores)//10)
    thr = np.percentile(scores[:baseline_len], 1)
    plt.axhline(thr, color='red', linestyle='--', label='1% Grundlinie')
    plt.xlabel('Zeit'); plt.ylabel('Entscheidungsfunktion (IF)')
    plt.title('IsolationForest Entscheidungsfunktion zur Zeit')
    plt.legend(); plt.grid(True, linestyle='--', alpha=0.4)
    plt.tight_layout(); plt.savefig(out_file, dpi=200); plt.close()


def plot_confusion(y_true, y_pred, out_file):
    cm = confusion_matrix(y_true, y_pred)
    disp = ConfusionMatrixDisplay(cm, display_labels=['Normal','Angriff'])
    disp.plot(cmap='Blues')
    plt.title('Confusion Matrix')
    plt.tight_layout()
    plt.savefig(out_file, dpi=200)
    plt.close()


def plot_pr_roc(y_true, score_or_vals, name, out_prefix):
    if name == 'Threshold':
        score_for_pr = score_or_vals
    else:
        score_for_pr = -score_or_vals
    prec, rec, _ = precision_recall_curve(y_true, score_for_pr)
    pr_auc = auc(rec, prec)
    plt.figure()
    plt.plot(rec, prec, label=f'{name} (AUC={pr_auc:.3f})')
    plt.xlabel('Sensitivität'); plt.ylabel('Präzision'); plt.title(f'Präzision-Sensitivität: {name}')
    plt.grid(True); plt.legend(); plt.tight_layout()
    plt.savefig(f'{out_prefix}_pr_curve_{name}.png', dpi=200); plt.close()
    fpr, tpr, _ = roc_curve(y_true, score_for_pr)
    roc_auc = auc(fpr, tpr)
    plt.figure()
    plt.plot(fpr, tpr, label=f'{name} (AUC={roc_auc:.3f})')
    plt.plot([0,1],[0,1],'k--', alpha=0.4)
    plt.xlabel('Falsch Positiv Rate'); plt.ylabel('Richtig Positiv Rate'); plt.title(f'ROC: {name}')
    plt.grid(True); plt.legend(); plt.tight_layout()
    plt.savefig(f'{out_prefix}_roc_curve_{name}.png', dpi=200); plt.close()
    return pr_auc, roc_auc


def plot_anomaly_histogram(scores, labels, out_file):
    plt.figure(figsize=(8,4))
    plt.hist(scores[labels==0], bins=50, alpha=0.6, label='normal')
    plt.hist(scores[labels==1], bins=50, alpha=0.6, label='Angriff')
    plt.xlabel('IF Entscheidungsfunktion (größer = normaler)')
    plt.ylabel('Anzahl')
    plt.title('Histogram der IF Werte (Kein Angriff vs. Angriff)')
    plt.legend()
    plt.tight_layout(); plt.savefig(out_file, dpi=200); plt.close()


def plot_cumulative_detection(df, preds_thresh, preds_if, sampling_interval, out_file):
    ts = df['timestamp']
    ground = np.cumsum(df['label']) * sampling_interval
    detected_thresh = np.cumsum((df['label'] & (preds_thresh==1)).astype(int)) * sampling_interval
    detected_if = np.cumsum((df['label'] & (preds_if==1)).astype(int)) * sampling_interval
    plt.figure(figsize=(12,5))
    plt.plot(ts, ground, label='Tatsächliche Angriffssekunden', color='black', linewidth=1.5)
    plt.plot(ts, detected_thresh, label='Grenzwert erkannte Angriffssekunden', color='red', linestyle='--')
    plt.plot(ts, detected_if, label='IF erkannte Angriffssekunden', color='orange', linestyle='-.')
    plt.xlabel('Zeit'); plt.ylabel('Kumulative erkannte Angriffssekunden')
    plt.title('Erkennung der Angriffszeit (größer = bessere Abdeckung)')
    plt.legend(); plt.grid(True); plt.tight_layout()
    plt.savefig(out_file, dpi=200); plt.close()


def plot_feature_correlation(df, features, out_file):
    corr = df[features].corr()
    plt.figure(figsize=(8,6))
    sns.heatmap(corr, annot=True, fmt='.2f', cmap='coolwarm', vmin=-1, vmax=1)
    plt.title('Korrelationsmatrix der Merkmale')
    plt.tight_layout(); plt.savefig(out_file, dpi=200); plt.close()


def plot_anomaly_scatter(df, xcol, ycol, scores, out_file):
    plt.figure(figsize=(8,6))
    sc = plt.scatter(df[xcol], df[ycol], c=scores, cmap='RdYlBu_r', s=35, edgecolors='k', alpha=0.9)
    plt.colorbar(sc, label='IF Entscheidungsfunktion (größer = normaler)')
    plt.xlabel(xcol); plt.ylabel(ycol); plt.title(f'{xcol} vs {ycol}, eingefärbt nach IF-Wert')
    plt.tight_layout(); plt.savefig(out_file, dpi=200); plt.close()

# ==========================================================
# Main
# ==========================================================
def main(args):
    os.makedirs('results', exist_ok=True)
    df, intervals = read_inputs(args.traffic, args.attacks)
    df = label_windows(df, intervals)

    # automatically detect sampling interval
    if len(df) > 1:
        sampling_interval = (df['timestamp'].iloc[1] - df['timestamp'].iloc[0]).total_seconds()
    else:
        sampling_interval = 1.0
    print(f"Detected sampling interval: {sampling_interval:.3f} s per row")

    # baseline in seconds -> convert to rows
    baseline_points = int(args.baseline_seconds / sampling_interval) if args.baseline_seconds else max(60, min(360, len(df)//10))
    print(f'Baseline length: {baseline_points} rows ({baseline_points * sampling_interval:.1f} s)')

    # Threshold detector
    preds_thresh, T = threshold_detector(df, baseline_points=baseline_points,
                                         feature=args.feature, quantile=args.quantile)
    print(f'Threshold on {args.feature} at quantile {args.quantile}: {T:.3f}')

    # IsolationForest detector
    preds_if_raw, preds_if_cal, if_scores, thr_if, features_used, clf = train_if(
        df, baseline_points=baseline_points, target_fp_rate=args.target_fp_rate)
    preds_if = preds_if_cal
    print(f'IF calibration threshold ({args.target_fp_rate*100:.2f}% baseline percentile) = {thr_if:.6f}')

    # Metrics
    y_true = df['label'].values
    p_t, r_t, f1_t = compute_metrics(y_true, preds_thresh)
    p_if, r_if, f1_if = compute_metrics(y_true, preds_if)
    print('\n=== Detection performance ===')
    print(f'Threshold: Precision={p_t:.3f}, Recall={r_t:.3f}, F1={f1_t:.3f}')
    print(f'IsolationForest: Precision={p_if:.3f}, Recall={r_if:.3f}, F1={f1_if:.3f}')

    # Delays
    delays_thresh = detection_delay_per_interval(df, preds_thresh, intervals)
    delays_if = detection_delay_per_interval(df, preds_if, intervals)
    print('\n=== Detection delays per attack interval (seconds) ===')
    for i, (s,e) in enumerate(intervals, start=1):
        print(f'Attack {i}: {s} -> {e} | Threshold delay: {delays_thresh[i-1]} | IF delay: {delays_if[i-1]}')

    # Save results
    out = df.copy()
    out['thresh_pred'] = preds_thresh
    out['if_pred'] = preds_if
    out['if_score'] = if_scores
    out.to_csv('results/predictions.csv', index=False)

    summary = pd.DataFrame({
        'Detector': ['Threshold','IsolationForest'],
        'Precision': [p_t, p_if],
        'Recall': [r_t, r_if],
        'F1': [f1_t, f1_if],
        'MeanDelay_s': [
            np.nanmean([d for d in delays_thresh if d is not None]) if any(d is not None for d in delays_thresh) else np.nan,
            np.nanmean([d for d in delays_if if d is not None]) if any(d is not None for d in delays_if) else np.nan
        ]
    })
    summary.to_csv('results/results_summary.csv', index=False)

    # Plots
    plot_time_series(df, intervals, preds_thresh, preds_if, 'results/results_ts_with_predictions.png')
    plot_if_scores(df, if_scores, 'results/results_if_scores.png')
    plot_confusion(y_true, preds_thresh, 'results/results_confusion_Threshold.png')
    plot_confusion(y_true, preds_if, 'results/results_confusion_IsolationForest.png')
    plot_pr_roc(y_true, df['requests_per_s'].values, 'Threshold', 'results')
    plot_pr_roc(y_true, if_scores, 'IsolationForest', 'results')
    plot_anomaly_histogram(if_scores, df['label'].values, 'results/results_anomaly_histogram.png')
    plot_cumulative_detection(df, preds_thresh, preds_if, sampling_interval, 'results/results_cumulative_detections.png')
    features_for_corr = ['requests_per_s','avg_latency_ms','accepted_conn_per_s','active_sockets','unique_src_ips']
    plot_feature_correlation(df, features_for_corr, 'results/results_feature_correlation.png')
    plot_anomaly_scatter(df, 'requests_per_s', 'unique_src_ips', if_scores, 'results/results_anomaly_scatter.png')

    print('\nSaved results in the results/ directory:')
    for f in sorted(os.listdir('results')):
        print(' -', f)

# ==========================================================
# CLI
# ==========================================================
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--traffic', required=True)
    parser.add_argument('--attacks', required=True)
    parser.add_argument('--baseline_seconds', type=float, default=30,
                        help='Seconds used as baseline (automatically converted to rows)')
    parser.add_argument('--feature', default='requests_per_s', help='Feature used for threshold detector')
    parser.add_argument('--quantile', type=float, default=0.95, help='Threshold quantile for baseline')
    parser.add_argument('--target_fp_rate', type=float, default=0.01,
                        help='Target false positive rate for IF calibration (e.g. 0.01)')
    args = parser.parse_args()
    main(args)
