"""Task 3: the coordinator of the mobile robot.

A coordinator is a ROS 2 node that steers running DiNeROS nets from outside, without changing them:
it reads the nets' OUTPUT signals and sets their INPUT signals. The base class CoordinatorNode
(package dineros_coordinator) does the ROS 2 part: it listens to the topics of the nets and calls
the hooks below; whatever a hook returns, it sends back to the nets.

Output signals (read them in on_reactive_update):
    battery_low      True while the battery is below 45 %          (from the battery)
    robot_busy       True while the robot handles a cube or charges (from the Controller net)
Input signals (return them from on_reactive_update):
    sorting_allowed  MainA-T0 may fire: the robot may fetch a new cube
    charge_allowed   ChargeWF-T0 may fire: the robot may charge
"""
import rclpy
from rclpy.executors import ExternalShutdownException

from dineros_coordinator.core.coordinator_node import CoordinatorNode


class SortingCoordinator(CoordinatorNode):

    def __init__(self):
        super().__init__('sorting_coordinator')
        self.last_sent = None

    def on_reactive_update(self, enabled_transitions: list, output_signals: dict) -> dict:
        """Called whenever a net publishes new output signals or enabled transitions.

        output_signals       e.g. {'battery_low': False, 'robot_busy': True}
        enabled_transitions  the transitions a net could fire now (not needed here)
        Return the input signals to set, e.g. {'sorting_allowed': True, 'charge_allowed': False},
        or None to leave them as they are (then you can still click them in the control panel).
        """
        battery_low = output_signals.get('battery_low', False)
        robot_busy = output_signals.get('robot_busy', False)

        # TODO: decide when the robot may fetch a new cube and when it may charge,
        #       and return both input signals.
        signals = {
            'sorting_allowed': not robot_busy and not battery_low,
            'charge_allowed': not robot_busy and bool(battery_low),
        }
        self.log(battery_low, robot_busy, signals)
        return signals

    def on_proactive_update(self, future_markings: dict) -> dict:
        """Called with predicted future markings. Not used in this exercise."""
        return None

    def on_adaptation_update(self, transition_id: str, drift: float, mode: str) -> dict:
        """Called when a transition is slower or faster than its timing window. Not used here."""
        return None

    def log(self, battery_low, robot_busy, signals):
        """Prints a decision once, when it changes."""
        if signals != self.last_sent:
            self.get_logger().info(f'battery_low={battery_low} robot_busy={robot_busy} -> {signals}')
            self.last_sent = signals


def main():
    rclpy.init()
    node = SortingCoordinator()
    try:
        rclpy.spin(node)              # wait for signals and call the hooks
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    except Exception:
        if rclpy.ok():                # Ctrl+C can stop rclpy while spinning; anything else is a bug
            raise
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
