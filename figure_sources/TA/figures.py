"""Traffic Sensor Location, T&F article figures at 34 pc."""
from sys import argv
from geography import street, reductions
from logic import contraction, repair
from portfolios import premium, budget
from limits import safety, computation, detour

functions = {
    '01': street,
    '03': contraction,
    '04': repair,
    '05': reductions,
    '06': premium,
    '07': budget,
    '09': detour,
    '10': safety,
    '11': computation,
}
if __name__ == '__main__':
    functions[argv[1]]().write()
