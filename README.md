# LiDRON Simulation

PX4, Gazebo and ROS 2 in Docker, flying our two drones as they are drawn in the CAD.

![Huntsman hovering over the landing pad in the simulator](docs/img/hover-field.png)

## Run it

1. Get the code and the settings file:

   ```bash
   git clone https://github.com/LiDRON7/Simulation.git
   cd Simulation
   cp .env.example .env
   ```

2. Open `.env` and set the lines for your machine:

   | Your machine | Set in `.env` |
   |---|---|
   | Linux desktop with an NVIDIA GPU | install `nvidia-container-toolkit`, add `-f docker-compose.gpu.yml` after the main file, then do the [window setup](docs/guide.md#the-gazebo-window-linux-desktop) |
   | No desktop, or you are on ssh | `HEADLESS=1` |
   | Laptop with no GPU, or a Mac | `HEADLESS=1`, and `SENSORS=off` if it runs too slowly |

3. Start it. The first build takes about 20 minutes and 10 GB, because it compiles PX4.

   ```bash
   docker compose -f docker-compose.dev.yml up --build
   ```

4. In a second terminal, check that it flies. It should end with `PASS`.

   ```bash
   tools/hover_test.sh
   ```

Stop it with `docker compose -f docker-compose.dev.yml down`.

## Pick the drone

Set `DRONE=huntsman` or `DRONE=widow` in `.env`, then restart.

| `huntsman` (default) | `widow` |
|---|---|
| ![Huntsman in the simulator](docs/img/huntsman.png) | ![Widow in the simulator](docs/img/widow.png) |
| Tarot 680 PRO, 4.26 kg | Storm Drone 6 V3, 1.88 kg |
| OAK-D Pro camera and a Velodyne Puck LITE | OAK-D Pro camera, no LiDAR |

## Fly the autonomy in it

Clone [Autonomous-Systems](https://github.com/LiDRON7/Autonomous-Systems) next to this repo. From that folder:

```bash
./scripts/simulation.sh up       # simulator + autonomy, same drone as this repo's .env
./scripts/sim_scenarios.sh       # every way a mission can end, PASS or FAIL
```

Every scenario in the default list passes on both drones. Widow has no LiDAR, so it skips the bad landing spot one.

![every scenario on both drones](docs/img/scenario-table-final.png)

`tools/record.sh` turns any scenario into videos from the drone's camera, the depth image, the LiDAR or a chase camera:

![chase view with the minimap](docs/img/record-chase.png)

## What is real and what is a guess

Weight, centre of mass, motor and sensor positions come from the CAD. Motor thrust is a guess: nobody has put a motor on a thrust stand yet, so don't read hover throttle, flight time or top speed off the simulator.

## More

[docs/guide.md](docs/guide.md) has the rest: flying by hand, what the camera and LiDAR see, every scenario and its result, recording, how fast it runs, rebuilding the models after a CAD change, and what to do when it breaks.
