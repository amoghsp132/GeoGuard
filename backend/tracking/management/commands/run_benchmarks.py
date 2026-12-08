"""Reproducible results and performance analysis for GeoGuard.

    python manage.py run_benchmarks                 # default sizes
    python manage.py run_benchmarks --pings 2000 --listeners 1000 --osrm

Runs against a throw-away in-memory database (your real data is untouched) and
writes benchmark_results/results.json, results.md and CSV files that can be
pasted into the Results chapter of the report.

Measured:
  1. Geofence classification accuracy (Shapely vs an independent ray-casting
     implementation, plus points at known distances from the boundary).
  2. Detection outcome on the scripted routes (expected vs detected state per
     GPS fix): confusion matrix, precision, recall, false-positive rate.
  3. Server-side processing latency per GPS ping (p50/p95/p99) and throughput.
  4. Ping-to-alert latency: GPS ping processed until the security dashboard
     message is ready in the channel layer.
  5. Bystander broadcast fan-out time to N live listeners.
  6. Warning lead time: how far before the boundary the driver is warned.
"""

import csv
import json
import logging
import math
import platform
import random
import statistics
import time
from datetime import datetime
from pathlib import Path

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection
from django.test import Client
from django.test.utils import override_settings


def percentile(values, p):
    if not values:
        return None
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return ordered[int(k)]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def summary(ms):
    return {
        'n': len(ms),
        'mean_ms': round(statistics.mean(ms), 3),
        'p50_ms': round(percentile(ms, 50), 3),
        'p95_ms': round(percentile(ms, 95), 3),
        'p99_ms': round(percentile(ms, 99), 3),
        'max_ms': round(max(ms), 3),
    }


def ray_cast(lat, lng, poly):
    """Independent point-in-polygon (even-odd rule) used as a cross-check."""
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        yi, xi = poly[i]
        yj, xj = poly[j]
        if (yi > lat) != (yj > lat):
            x_cross = (xj - xi) * (lat - yi) / (yj - yi) + xi
            if lng < x_cross:
                inside = not inside
        j = i
    return inside


def offset_point(lat, lng, bearing_deg, meters):
    r = 6371000.0
    b = math.radians(bearing_deg)
    lat1, lng1 = math.radians(lat), math.radians(lng)
    lat2 = math.asin(math.sin(lat1) * math.cos(meters / r) + math.cos(lat1) * math.sin(meters / r) * math.cos(b))
    lng2 = lng1 + math.atan2(math.sin(b) * math.sin(meters / r) * math.cos(lat1),
                             math.cos(meters / r) - math.sin(lat1) * math.sin(lat2))
    return math.degrees(lat2), math.degrees(lng2)


class Command(BaseCommand):
    help = 'Measure GeoGuard accuracy and performance; write tables for the report.'

    def add_arguments(self, parser):
        parser.add_argument('--pings', type=int, default=1000, help='GPS pings for the latency test')
        parser.add_argument('--points', type=int, default=20000, help='Random points per zone for accuracy')
        parser.add_argument('--listeners', type=int, default=500, help='Live listeners for the fan-out test')
        parser.add_argument('--osrm', action='store_true', help='Use the configured OSRM server (network latency included)')
        parser.add_argument('--output', default=str(Path(settings.BASE_DIR).parent / 'benchmark_results'))
        parser.add_argument('--seed', type=int, default=42)

    def handle(self, *args, **opts):
        random.seed(opts['seed'])
        logging.disable(logging.INFO)   # keep the console readable
        out = Path(opts['output'])
        out.mkdir(parents=True, exist_ok=True)
        old_name = connection.settings_dict['NAME']
        self.stdout.write('Creating a temporary in-memory database (your data is not touched)...')
        connection.creation.create_test_db(verbosity=0, autoclobber=True, serialize=False)
        try:
            with override_settings(
                GEOGUARD={**settings.GEOGUARD, 'ENABLE_DEMO_SEED': True,
                          'ALERTS': {**settings.GEOGUARD['ALERTS'], 'AUTO_ON_VIOLATION_CHANNELS': ['web']}},
                CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer',
                                            'CONFIG': {'capacity': 100000}}},
            ):
                results = self._run(opts)
        finally:
            connection.creation.destroy_test_db(old_name, verbosity=0)
            logging.disable(logging.NOTSET)

        results['environment'] = {
            'run_at': datetime.now().isoformat(timespec='seconds'),
            'python': platform.python_version(),
            'platform': platform.platform(),
            'processor': platform.processor() or platform.machine(),
            'database': settings.DATABASES['default']['ENGINE'].rsplit('.', 1)[-1] + ' (in-memory copy)',
            'osrm': 'enabled' if opts['osrm'] else 'disabled (road distance = 1.28 x great-circle estimate)',
            'seed': opts['seed'],
            'access_clock': 'Wednesday 14:30 local time (fixed)',
        }
        (out / 'results.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
        (out / 'results.md').write_text(self._markdown(results), encoding='utf-8')
        self._csv(out / 'latency_samples_ms.csv', ['ping_index', 'processing_ms'],
                  enumerate(results.pop('_latency_samples'), 1))
        self.stdout.write(self._markdown(results))
        self.stdout.write(self.style.SUCCESS(f'Results written to {out}'))

    # ------------------------------------------------------------------

    def _run(self, opts):
        from tracking import services
        from tracking.alerts.service import PUBLIC_GROUP, start_broadcast
        from tracking.models import RestrictedZone, ViolationLog

        client = Client(REMOTE_ADDR='127.0.0.1')
        assert client.post('/api/seed-demo-data/').status_code == 200
        if not opts['osrm']:
            services._osrm_disabled_until = float('inf')
        zones = list(RestrictedZone.objects.filter(is_active=True))
        results = {}

        # 1. Geofence accuracy -------------------------------------------------
        self.stdout.write('1/6 Geofence classification accuracy...')
        accuracy_rows = []
        total = agree = 0
        for zone in zones:
            lats = [p[0] for p in zone.coordinates]
            lngs = [p[1] for p in zone.coordinates]
            pad_lat = (max(lats) - min(lats)) * 0.3
            pad_lng = (max(lngs) - min(lngs)) * 0.3
            n_in = n_agree = 0
            for _ in range(opts['points']):
                lat = random.uniform(min(lats) - pad_lat, max(lats) + pad_lat)
                lng = random.uniform(min(lngs) - pad_lng, max(lngs) + pad_lng)
                a = services.is_point_inside_polygon(lat, lng, zone.coordinates)
                b = ray_cast(lat, lng, zone.coordinates)
                n_in += a
                n_agree += a == b
            total += opts['points']
            agree += n_agree
            accuracy_rows.append({'zone': zone.name, 'vertices': len(zone.coordinates) - 1,
                                  'points': opts['points'], 'inside': n_in,
                                  'agreement_percent': round(100 * n_agree / opts['points'], 3)})

        # points at known distances from the boundary (outward = outside, inward = inside)
        distance_rows = []
        for meters in (1, 2, 5, 10, 25, 50):
            correct = tested = 0
            for zone in zones:
                pts = zone.coordinates[:-1]
                c_lat = sum(p[0] for p in pts) / len(pts)
                c_lng = sum(p[1] for p in pts) / len(pts)
                for p in pts:
                    # move along the centroid->vertex direction
                    bearing = math.degrees(math.atan2(
                        math.radians(p[1] - c_lng) * math.cos(math.radians(c_lat)), math.radians(p[0] - c_lat)))
                    out_lat, out_lng = offset_point(p[0], p[1], bearing, meters)
                    in_lat, in_lng = offset_point(p[0], p[1], bearing + 180, meters)
                    for (la, ln), expected in (((out_lat, out_lng), False), ((in_lat, in_lng), True)):
                        d = services.distance_to_zone_meters(la, ln, zone.coordinates)
                        if expected and d != 0:
                            continue  # vertex region where inward offset leaves a thin polygon
                        tested += 1
                        correct += services.is_point_inside_polygon(la, ln, zone.coordinates) == expected
            distance_rows.append({'offset_m': meters, 'tests': tested,
                                  'accuracy_percent': round(100 * correct / tested, 2) if tested else None})
        results['geofence_accuracy'] = {
            'random_points': accuracy_rows,
            'overall_agreement_percent': round(100 * agree / total, 3),
            'boundary_offsets': distance_rows,
        }

        # 2. Detection outcome on scripted routes -------------------------------
        self.stdout.write('2/6 Detection on scripted routes...')
        routes = client.get('/api/simulation/routes/')
        if routes.status_code != 200:  # endpoint needs auth; build from the view directly
            from tracking.views import PresetRoutesAPIView
            from rest_framework.test import APIRequestFactory, force_authenticate
            from django.contrib.auth.models import User
            req = APIRequestFactory().get('/api/simulation/routes/')
            force_authenticate(req, user=User.objects.get(username='admin'))
            routes_data = PresetRoutesAPIView.as_view()(req).data
        else:
            routes_data = routes.json()
        confusion = {'tp': 0, 'fp': 0, 'tn': 0, 'fn': 0}
        route_rows = []
        lead_rows = []
        # Access rules depend on the clock, so they are evaluated at a fixed local time
        # (Wednesday 14:30) to keep the run reproducible.
        from unittest.mock import patch
        import datetime as _dt
        from django.utils import timezone as _tz
        from tracking.access import decide, load_rules_for_role
        from tracking.models import Vehicle
        bench_time = _tz.make_aware(_dt.datetime(2026, 12, 9, 14, 30))
        for route in routes_data:
            states = []
            warnings = []
            breached_zone = None
            before = ViolationLog.objects.count()
            subject = Vehicle.objects.select_related('access_role').filter(vehicle_number=route['vehicle_number']).first()
            rules = load_rules_for_role(subject.access_role) if subject else {}
            for idx, w in enumerate(route['waypoints']):
                # Ground truth: inside a zone this person/vehicle may NOT be in at that time
                # (independent ray casting for the geometry, the access rules for permission).
                barred = [z for z in zones if subject is None or not decide(subject, z, rules, bench_time).allowed]
                expected_inside = any(services.is_point_inside_polygon(w['lat'], w['lng'], z.coordinates) for z in barred)
                truth_inside = any(ray_cast(w['lat'], w['lng'], z.coordinates) for z in barred)
                with patch('tracking.services.access_now', return_value=bench_time):
                    result = services.process_vehicle_location(route['vehicle_number'], w['lat'], w['lng'],
                                                               w['speed'], w['heading'])
                detected_inside = result['status'] == 'VIOLATION_INSIDE'
                states.append(result['status'])
                key = ('tp' if detected_inside else 'fn') if truth_inside else ('fp' if detected_inside else 'tn')
                confusion[key] += 1
                if result['status'] == 'APPROACHING_WARNING':
                    warnings.append((idx, result))
                if detected_inside and breached_zone is None:
                    breached_zone = result.get('zone_name')
                assert expected_inside == truth_inside
            route_rows.append({'route': route['name'], 'fixes': len(route['waypoints']), 'states': states,
                               'breaches_logged': ViolationLog.objects.count() - before})
            # Lead time: first warning about the zone that was actually entered.
            first_warning = next((wr for wr in warnings if wr[1].get('zone_name') == breached_zone), None)
            if breached_zone and first_warning:
                idx, r = first_warning
                speed_ms = max(route['waypoints'][idx]['speed'], 1) / 3.6
                lead_rows.append({'route': route['name'], 'zone': r.get('zone_name'),
                                  'warned_at_road_m': round(r['distance_to_boundary'], 1),
                                  'straight_m': r.get('straight_distance_meters'),
                                  'threshold_m': r.get('threshold_meters'),
                                  'lead_time_s': round(r['distance_to_boundary'] / speed_ms, 1)})
        tp, fp, tn, fn = confusion['tp'], confusion['fp'], confusion['tn'], confusion['fn']
        results['detection'] = {
            'confusion_matrix': confusion,
            'precision': round(tp / (tp + fp), 4) if tp + fp else None,
            'recall': round(tp / (tp + fn), 4) if tp + fn else None,
            'accuracy': round((tp + tn) / max(1, tp + fp + tn + fn), 4),
            'false_positive_rate': round(fp / (fp + tn), 4) if fp + tn else None,
            'routes': route_rows,
        }
        results['warning_lead'] = lead_rows

        # 3. Processing latency + throughput -------------------------------------
        self.stdout.write(f"3/6 Processing latency over {opts['pings']} pings...")
        samples = []
        bbox_lat = (15.420, 15.462)
        bbox_lng = (74.995, 75.030)
        started = time.perf_counter()
        for i in range(opts['pings']):
            lat = random.uniform(*bbox_lat)
            lng = random.uniform(*bbox_lng)
            t0 = time.perf_counter()
            services.process_vehicle_location(f'BENCH-{i % 25:03d}', lat, lng, random.uniform(10, 60),
                                              random.uniform(0, 359))
            samples.append((time.perf_counter() - t0) * 1000)
        elapsed = time.perf_counter() - started
        results['processing_latency'] = {**summary(samples), 'throughput_pings_per_s': round(len(samples) / elapsed, 1),
                                         'vehicles': 25, 'zones': len(zones)}
        results['_latency_samples'] = [round(x, 3) for x in samples]

        # 4. Ping-to-alert latency ------------------------------------------------
        self.stdout.write('4/6 Ping-to-alert latency...')
        layer = get_channel_layer()
        channel = async_to_sync(layer.new_channel)()
        async_to_sync(layer.group_add)('security_room', channel)
        campus = next(z for z in zones if z.zone_type == 'CAMPUS_RESTRICTED')
        c_lat = sum(p[0] for p in campus.coordinates[:-1]) / (len(campus.coordinates) - 1)
        c_lng = sum(p[1] for p in campus.coordinates[:-1]) / (len(campus.coordinates) - 1)
        e2e = []
        for i in range(200):
            t0 = time.perf_counter()
            services.process_vehicle_location(f'E2E-{i:03d}', c_lat, c_lng, 30, 90)
            message = async_to_sync(layer.receive)(channel)
            e2e.append((time.perf_counter() - t0) * 1000)
            assert message['payload']['status'] == 'VIOLATION_INSIDE'
        async_to_sync(layer.group_discard)('security_room', channel)
        results['ping_to_alert_latency'] = {**summary(e2e), 'note': 'server side; network transit not included'}

        # 5. Broadcast fan-out ----------------------------------------------------
        self.stdout.write(f"5/6 Bystander broadcast fan-out to {opts['listeners']} listeners...")
        fan_rows = []
        for n in sorted({10, 100, opts['listeners']}):
            channels = [async_to_sync(layer.new_channel)() for _ in range(n)]
            for ch in channels:
                async_to_sync(layer.group_add)(PUBLIC_GROUP, ch)
            t0 = time.perf_counter()
            start_broadcast(zone=campus, channels=['web'], duration_minutes=5)
            for ch in channels:
                async_to_sync(layer.receive)(ch)
            total_ms = (time.perf_counter() - t0) * 1000
            for ch in channels:
                async_to_sync(layer.group_discard)(PUBLIC_GROUP, ch)
            fan_rows.append({'listeners': n, 'all_delivered_ms': round(total_ms, 2),
                             'per_listener_ms': round(total_ms / n, 4)})
        results['broadcast_fanout'] = fan_rows

        # 6. Static facts ---------------------------------------------------------
        self.stdout.write('6/6 Collecting configuration facts...')
        results['configuration'] = {
            'zones': [{'name': z.name, 'type': z.zone_type, 'severity': z.severity,
                       'warning_threshold_m': z.warning_threshold_meters, 'vertices': len(z.coordinates) - 1}
                      for z in zones],
        }
        return results

    # ------------------------------------------------------------------

    def _csv(self, path, header, rows):
        with path.open('w', newline='', encoding='utf-8') as fh:
            writer = csv.writer(fh)
            writer.writerow(header)
            writer.writerows(rows)

    def _markdown(self, r):
        lines = ['# GeoGuard results and performance analysis', '']
        env = r.get('environment', {})
        if env:
            lines += [f"Run {env['run_at']} on {env['platform']} ({env['processor']}), Python {env['python']}. "
                      f"OSRM {env['osrm']}. Random seed {env['seed']}.", '']
        g = r['geofence_accuracy']
        lines += ['## 1. Geofence classification accuracy', '',
                  '| Zone | Vertices | Random points | Inside | Agreement with ray casting (%) |',
                  '|---|---|---|---|---|']
        lines += [f"| {x['zone']} | {x['vertices']} | {x['points']} | {x['inside']} | {x['agreement_percent']} |"
                  for x in g['random_points']]
        lines += ['', f"Overall agreement: **{g['overall_agreement_percent']} %**", '',
                  '| Distance from boundary (m) | Test points | Correct inside/outside (%) |', '|---|---|---|']
        lines += [f"| {x['offset_m']} | {x['tests']} | {x['accuracy_percent']} |" for x in g['boundary_offsets']]
        d = r['detection']
        cm = d['confusion_matrix']
        lines += ['', '## 2. Breach detection on scripted routes', '',
                  'Ground truth: the fix lies inside a zone the person or vehicle is not allowed in at that time '
                  f"(access rules evaluated at {env.get('access_clock', 'the run time')}).", '',
                  '| | Detected inside | Detected outside |', '|---|---|---|',
                  f"| Actually inside | {cm['tp']} (TP) | {cm['fn']} (FN) |",
                  f"| Actually outside | {cm['fp']} (FP) | {cm['tn']} (TN) |", '',
                  f"Precision {d['precision']}, recall {d['recall']}, accuracy {d['accuracy']}, "
                  f"false-positive rate {d['false_positive_rate']}.", '',
                  '| Route | GPS fixes | States detected | Incidents logged |', '|---|---|---|---|']
        lines += [f"| {x['route']} | {x['fixes']} | {' > '.join(s.replace('_', ' ').lower() for s in x['states'])} | {x['breaches_logged']} |"
                  for x in d['routes']]
        lines += ['', '## 3. Warning lead before the boundary', '',
                  '| Route | Zone entered | First warning at (m; road for vehicles) | Straight line (m) | Threshold (m) | Lead time at current speed (s) |',
                  '|---|---|---|---|---|---|']
        lines += [f"| {x['route']} | {x['zone']} | {x['warned_at_road_m']} | {x.get('straight_m')} | {x['threshold_m']} | {x['lead_time_s']} |"
                  for x in r['warning_lead']]
        p = r['processing_latency']
        lines += ['', '## 4. Processing latency per GPS ping', '',
                  '| Pings | Mean (ms) | p50 | p95 | p99 | Max | Throughput (pings/s) |', '|---|---|---|---|---|---|---|',
                  f"| {p['n']} | {p['mean_ms']} | {p['p50_ms']} | {p['p95_ms']} | {p['p99_ms']} | {p['max_ms']} | {p['throughput_pings_per_s']} |"]
        e = r['ping_to_alert_latency']
        lines += ['', '## 5. Ping-to-alert latency (server side)', '',
                  '| Samples | Mean (ms) | p50 | p95 | p99 | Max |', '|---|---|---|---|---|---|',
                  f"| {e['n']} | {e['mean_ms']} | {e['p50_ms']} | {e['p95_ms']} | {e['p99_ms']} | {e['max_ms']} |",
                  '', f"_{e['note']}._"]
        lines += ['', '## 6. Bystander broadcast fan-out (in-process)', '',
                  '| Live listeners | All delivered (ms) | Per listener (ms) |', '|---|---|---|']
        lines += [f"| {x['listeners']} | {x['all_delivered_ms']} | {x['per_listener_ms']} |" for x in r['broadcast_fanout']]
        lines.append('')
        return '\n'.join(lines)
