"""Local synchronous gRPC service backed only by the Parser JSON."""

import argparse
from concurrent import futures
import logging
import math
import threading

import grpc

from data import DataError, load_packing_data, normalize_text
import packing_pb2 as pb
import packing_pb2_grpc as rpc

DEFAULT_ADDRESS = '127.0.0.1:50051'


class PackingService(rpc.PackingServiceServicer):
    def __init__(self, data_path=None, demo_delay=0.0):
        if not math.isfinite(demo_delay) or demo_delay < 0:
            raise ValueError('demo_delay must be a finite nonnegative number')
        self.data_path = data_path
        self.demo_delay = demo_delay

    def _load(self, context):
        try:
            return load_packing_data(self.data_path)
        except DataError as exc:
            context.abort(grpc.StatusCode.FAILED_PRECONDITION, str(exc))
        except Exception:
            logging.exception('Unexpected error loading packing data')
            context.abort(grpc.StatusCode.INTERNAL, 'Nepričakovana napaka pri branju podatkov.')

    @staticmethod
    def _required(value, context):
        value = normalize_text(value)
        if not value:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, 'Vnesite neprazno vrednost.')
        return value

    @staticmethod
    def _require_category(category, data, context):
        if category not in data:
            context.abort(grpc.StatusCode.NOT_FOUND, 'Izbrana kategorija ne obstaja.')

    def GetCategories(self, request, context):
        return pb.CategoriesResponse(categories=self._load(context))

    def GetItemsByCategory(self, request, context):
        category = self._required(request.category, context)
        data = self._load(context)
        self._require_category(category, data, context)
        return pb.ItemsResponse(items=[pb.PackingItem(name=name, category=category) for name in data[category]])

    def SearchItems(self, request, context):
        query = self._required(request.query, context).casefold()
        data = self._load(context)
        return pb.ItemsResponse(items=[pb.PackingItem(name=name, category=category) for category, names in data.items() for name in names if query in name.casefold()])

    def StreamPackingItems(self, request, context):
        if not request.categories:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, 'Izberite vsaj eno kategorijo.')
        categories = list(dict.fromkeys(self._required(value, context) for value in request.categories))
        data = self._load(context)
        for category in categories:
            self._require_category(category, data, context)
        cancelled = threading.Event()
        context.add_callback(cancelled.set)
        first = True
        for category in categories:
            for name in data[category]:
                if not context.is_active():
                    return
                if not first and self.demo_delay and cancelled.wait(self.demo_delay):
                    return
                if not context.is_active():
                    return
                yield pb.PackingItem(name=name, category=category)
                first = False


def create_server(address=DEFAULT_ADDRESS, data_path=None, demo_delay=0.0):
    """Return an unstarted server and bound port; :0 chooses a free test port."""
    service = PackingService(data_path, demo_delay)
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    rpc.add_PackingServiceServicer_to_server(service, server)
    port = server.add_insecure_port(address)
    if not port:
        raise RuntimeError(f'Cannot bind gRPC server to {address}')
    return server, port


def main():
    parser = argparse.ArgumentParser(description='SmartPack lokalni gRPC strežnik')
    parser.add_argument('--demo-delay', type=float, default=0.0, help='Razmak med sporočili v sekundah (npr. 0.15).')
    args = parser.parse_args()
    if not math.isfinite(args.demo_delay) or args.demo_delay < 0:
        parser.error('--demo-delay mora biti končno nenegativno število')
    server, _ = create_server(demo_delay=args.demo_delay)
    server.start()
    print(f'SmartPack gRPC strežnik je zagnan.\nNaslov: {DEFAULT_ADDRESS}', flush=True)
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop(2).wait()


if __name__ == '__main__':
    main()
