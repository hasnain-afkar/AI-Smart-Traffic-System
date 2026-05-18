from smart_traffic_system import config
from smart_traffic_system.models.car import Car
from smart_traffic_system.models.pedestrian import PedestrianAgent


class Environment:
    def __init__(self) -> None:
        self.cars: list[Car] = []
        self.pedestrians: list[PedestrianAgent] = []
        self._lane_count = config.lane_count

    @property
    def lane_count(self) -> int:
        return self._lane_count

    def advance(self, dt_s: float) -> None:
        for car in self.cars:
            car.position_m += car.speed_mps * dt_s
