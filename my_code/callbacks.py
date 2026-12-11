"""Task 2: callbacks of the robot.

A callback is a function that the engine calls when a transition fires. It gets the tokens of the
transition and returns the token that goes on. Here each callback asks the simulator to do
something. The token's data says what, e.g. {"object_id": "cube_red", "target": "desk"}.
"""
from mobile_ur5e_interfaces.srv import DriveTo, PickObject, PlaceObject
from sorting_robot.helpers import call_service, token_data


def drive(tokens):                       # transition Drive-Drive
    # TODO: where should the robot drive? (see pick)
    target = token_data(tokens)['target']
    call_service('/drive_to', DriveTo, target=target)
    return tokens[0]


def pick(tokens):                        # transition Pick-Pick
    cube = token_data(tokens)['object_id']
    call_service('/pick_object', PickObject, object_id=cube)
    return tokens[0]


def place(tokens):                       # transition Drop-Drop
    call_service('/place_object', PlaceObject, accept='Nothing to place')
    return tokens[0]
