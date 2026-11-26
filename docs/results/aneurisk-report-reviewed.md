<!-- run on main a7b0c39 with reviewed aneurysm points, 2026-11-26 -->
# Batch report

**passed 17 / total 103 (17%)**

| category | count |
|---|---|
| passed | 17 |
| failed | 1 |
| out_of_device_range | 72 |
| error | 13 |

| case | category | failing checks | coverage | seconds | note |
|---|---|---|---|---|---|
| 0013 | error |  |  | 4.9 | PlacementError: the aneurysm point is 11.4 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0019 | error |  |  | 5.1 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0036 | error |  |  | 6.8 | PlacementError: the aneurysm point is 10.3 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0039 | error |  |  | 6.6 | PlacementError: the aneurysm point is 11.5 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0041 | error |  |  | 3.0 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0044 | error |  |  | 5.3 | PlacementError: the aneurysm point is 11.5 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0048 | error |  |  | 3.3 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0049 | error |  |  | 2.7 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0056 | error |  |  | 2.0 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0059 | error |  |  | 2.7 | PlacementError: the aneurysm point is 11.1 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0070 | error |  |  | 1.9 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0087 | error |  |  | 1.7 | PlacementError: no aneurysm opening found beside the path at the aneurysm point |
| 0098 | error |  |  | 3.3 | PlacementError: the aneurysm point is 10.7 mm from the nearest centreline (limit 10 mm); is it on this vessel? |
| 0065 | failed | kinks | 25.5% | 5.8 |  |
| 0001 | out_of_device_range |  |  | 2.7 | the vessel tapers to 2.20 mm at a stent end, more than 30% below the 3.5 mm device that the widest part needs; no single |
| 0002 | out_of_device_range |  |  | 5.4 | parent vessel is 5.26 mm wide under the stent; devices treat 2.0–5.0 mm vessels |
| 0006 | out_of_device_range |  |  | 3.3 | the vessel tapers to 2.48 mm at a stent end, more than 30% below the 4.75 mm device that the widest part needs; no singl |
| 0008 | out_of_device_range |  |  | 7.6 | the vessel tapers to 2.26 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0009 | out_of_device_range |  |  | 3.2 | the vessel tapers to 1.24 mm at a stent end, more than 30% below the 2.5 mm device that the widest part needs; no single |
| 0010 | out_of_device_range |  |  | 2.8 | the vessel tapers to 1.67 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0011 | out_of_device_range |  |  | 2.4 | the vessel tapers to 1.86 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0012 | out_of_device_range |  |  | 5.4 | the stent would run from 78.7 to 102.1 mm along a 98.4 mm path; the aneurysm is too close to a vessel end |
| 0014 | out_of_device_range |  |  | 5.4 | parent vessel is 5.17 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0017 | out_of_device_range |  |  | 4.0 | the vessel tapers to 1.45 mm at a stent end, more than 30% below the 4.0 mm device that the widest part needs; no single |
| 0018 | out_of_device_range |  |  | 2.5 | the vessel tapers to 2.12 mm at a stent end, more than 30% below the 4.0 mm device that the widest part needs; no single |
| 0020 | out_of_device_range |  |  | 2.2 | the vessel tapers to 1.39 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0021 | out_of_device_range |  |  | 4.0 | the vessel tapers to 1.58 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0022 | out_of_device_range |  |  | 2.5 | the vessel tapers to 2.83 mm at a stent end, more than 30% below the 4.25 mm device that the widest part needs; no singl |
| 0026 | out_of_device_range |  |  | 3.1 | parent vessel is 6.08 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0027 | out_of_device_range |  |  | 3.4 | the vessel tapers to 3.09 mm at a stent end, more than 30% below the 4.5 mm device that the widest part needs; no single |
| 0028a | out_of_device_range |  |  | 3.7 | the stent would run from 51.1 to 68.5 mm along a 68.0 mm path; the aneurysm is too close to a vessel end |
| 0028b | out_of_device_range |  |  | 3.6 | the vessel tapers to 1.31 mm at a stent end, more than 30% below the 2.5 mm device that the widest part needs; no single |
| 0029 | out_of_device_range |  |  | 3.3 | parent vessel is 1.31 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0030 | out_of_device_range |  |  | 2.6 | the vessel tapers to 1.49 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0031 | out_of_device_range |  |  | 4.6 | the vessel tapers to 1.19 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0032 | out_of_device_range |  |  | 2.8 | the vessel tapers to 1.63 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0033 | out_of_device_range |  |  | 8.7 | the vessel tapers to 1.83 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0034 | out_of_device_range |  |  | 4.0 | the vessel tapers to 2.46 mm at a stent end, more than 30% below the 3.75 mm device that the widest part needs; no singl |
| 0035 | out_of_device_range |  |  | 6.0 | the vessel tapers to 2.25 mm at a stent end, more than 30% below the 3.5 mm device that the widest part needs; no single |
| 0037 | out_of_device_range |  |  | 3.4 | the vessel tapers to 2.25 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0038 | out_of_device_range |  |  | 5.0 | the vessel tapers to 1.85 mm at a stent end, more than 30% below the 4.75 mm device that the widest part needs; no singl |
| 0040 | out_of_device_range |  |  | 3.3 | the vessel tapers to 2.62 mm at a stent end, more than 30% below the 3.75 mm device that the widest part needs; no singl |
| 0042 | out_of_device_range |  |  | 4.5 | the vessel tapers to 2.70 mm at a stent end, more than 30% below the 4.5 mm device that the widest part needs; no single |
| 0043 | out_of_device_range |  |  | 1.7 | the vessel tapers to 1.85 mm at a stent end, more than 30% below the 3.5 mm device that the widest part needs; no single |
| 0045 | out_of_device_range |  |  | 4.4 | the vessel tapers to 1.86 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0046 | out_of_device_range |  |  | 7.8 | the vessel tapers to 2.46 mm at a stent end, more than 30% below the 4.5 mm device that the widest part needs; no single |
| 0047 | out_of_device_range |  |  | 3.5 | parent vessel is 1.76 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0050 | out_of_device_range |  |  | 2.1 | the stent would run from 56.3 to 76.5 mm along a 73.0 mm path; the aneurysm is too close to a vessel end |
| 0051 | out_of_device_range |  |  | 1.9 | the stent would run from 46.9 to 65.6 mm along a 65.3 mm path; the aneurysm is too close to a vessel end |
| 0052 | out_of_device_range |  |  | 3.8 | the vessel tapers to 1.91 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0053 | out_of_device_range |  |  | 5.1 | the stent would run from 91.4 to 111.8 mm along a 105.5 mm path; the aneurysm is too close to a vessel end |
| 0054 | out_of_device_range |  |  | 1.3 | the vessel tapers to 1.35 mm at a stent end, more than 30% below the 3.25 mm device that the widest part needs; no singl |
| 0055 | out_of_device_range |  |  | 3.9 | the vessel tapers to 1.65 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0057a | out_of_device_range |  |  | 4.5 | parent vessel is 1.75 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0057b | out_of_device_range |  |  | 4.4 | the vessel tapers to 1.60 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0058 | out_of_device_range |  |  | 3.9 | the stent would run from 87.0 to 107.4 mm along a 99.7 mm path; the aneurysm is too close to a vessel end |
| 0060 | out_of_device_range |  |  | 3.4 | the stent would run from 76.4 to 99.3 mm along a 94.4 mm path; the aneurysm is too close to a vessel end |
| 0061 | out_of_device_range |  |  | 1.1 | parent vessel is 1.82 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0062 | out_of_device_range |  |  | 3.7 | the vessel tapers to 1.83 mm at a stent end, more than 30% below the 4.5 mm device that the widest part needs; no single |
| 0063 | out_of_device_range |  |  | 8.2 | the vessel tapers to 1.53 mm at a stent end, more than 30% below the 4.5 mm device that the widest part needs; no single |
| 0068 | out_of_device_range |  |  | 1.8 | the vessel tapers to 1.51 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0069 | out_of_device_range |  |  | 1.9 | parent vessel is 1.97 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0071 | out_of_device_range |  |  | 3.4 | the vessel tapers to 1.82 mm at a stent end, more than 30% below the 3.5 mm device that the widest part needs; no single |
| 0072 | out_of_device_range |  |  | 7.1 | parent vessel is 6.48 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0073 | out_of_device_range |  |  | 2.1 | the stent would run from 57.9 to 75.5 mm along a 75.0 mm path; the aneurysm is too close to a vessel end |
| 0074a | out_of_device_range |  |  | 3.1 | the vessel tapers to 2.00 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0074b | out_of_device_range |  |  | 3.0 | the vessel tapers to 1.88 mm at a stent end, more than 30% below the 2.75 mm device that the widest part needs; no singl |
| 0075 | out_of_device_range |  |  | 5.0 | parent vessel is 6.38 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0076 | out_of_device_range |  |  | 3.4 | the vessel tapers to 0.71 mm at a stent end, more than 30% below the 3.75 mm device that the widest part needs; no singl |
| 0077 | out_of_device_range |  |  | 2.9 | the vessel tapers to 1.39 mm at a stent end, more than 30% below the 3.0 mm device that the widest part needs; no single |
| 0078 | out_of_device_range |  |  | 1.9 | the vessel tapers to 1.40 mm at a stent end, more than 30% below the 3.5 mm device that the widest part needs; no single |
| 0079 | out_of_device_range |  |  | 4.8 | the vessel tapers to 1.23 mm at a stent end, more than 30% below the 2.5 mm device that the widest part needs; no single |
| 0081 | out_of_device_range |  |  | 2.5 | parent vessel is 1.44 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0082 | out_of_device_range |  |  | 2.7 | the stent would run from 68.0 to 91.2 mm along a 89.9 mm path; the aneurysm is too close to a vessel end |
| 0083 | out_of_device_range |  |  | 4.4 | parent vessel is 1.87 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0084 | out_of_device_range |  |  | 2.8 | parent vessel is 1.61 mm wide at the landing zones; devices treat 2.0–5.0 mm vessels |
| 0085 | out_of_device_range |  |  | 2.2 | the vessel tapers to 2.51 mm at a stent end, more than 30% below the 3.75 mm device that the widest part needs; no singl |
| 0086 | out_of_device_range |  |  | 3.2 | the vessel tapers to 3.24 mm at a stent end, more than 30% below the 4.75 mm device that the widest part needs; no singl |
| 0088b | out_of_device_range |  |  | 4.1 | parent vessel is 5.19 mm wide under the stent; devices treat 2.0–5.0 mm vessels |
| 0091 | out_of_device_range |  |  | 1.6 | the stent would run from 33.1 to 55.7 mm along a 50.8 mm path; the aneurysm is too close to a vessel end |
| 0092 | out_of_device_range |  |  | 2.9 | the vessel tapers to 1.75 mm at a stent end, more than 30% below the 2.5 mm device that the widest part needs; no single |
| 0094 | out_of_device_range |  |  | 1.4 | the stent would run from 33.4 to 54.1 mm along a 52.4 mm path; the aneurysm is too close to a vessel end |
| 0095 | out_of_device_range |  |  | 1.2 | the stent would run from 24.8 to 45.6 mm along a 38.0 mm path; the aneurysm is too close to a vessel end |
| 0096 | out_of_device_range |  |  | 1.2 | the stent would run from 3.8 to 24.0 mm along a 21.9 mm path; the aneurysm is too close to a vessel end |
| 0097 | out_of_device_range |  |  | 2.1 | the vessel tapers to 2.90 mm at a stent end, more than 30% below the 4.25 mm device that the widest part needs; no singl |
| 0099 | out_of_device_range |  |  | 2.3 | the vessel tapers to 1.25 mm at a stent end, more than 30% below the 2.5 mm device that the widest part needs; no single |
| 0003 | passed |  | 24.4% | 6.3 |  |
| 0004 | passed |  | 28.8% | 6.3 |  |
| 0005 | passed |  | 26.9% | 7.1 |  |
| 0007 | passed |  | 20.0% | 11.6 |  |
| 0015 | passed |  | 26.0% | 6.5 |  |
| 0016 | passed |  | 25.9% | 7.3 |  |
| 0023 | passed |  | 27.4% | 5.3 |  |
| 0024 | passed |  | 20.2% | 5.9 |  |
| 0025 | passed |  | 28.7% | 6.9 |  |
| 0064 | passed |  | 17.1% | 8.2 |  |
| 0066 | passed |  | 26.6% | 8.4 |  |
| 0067 | passed |  | 21.3% | 6.8 |  |
| 0080 | passed |  | 31.2% | 7.2 |  |
| 0088a | passed |  | 24.5% | 8.4 |  |
| 0089 | passed |  | 18.3% | 7.3 |  |
| 0090 | passed |  | 21.1% | 8.9 |  |
| 0093 | passed |  | 36.4% | 5.8 |  |
