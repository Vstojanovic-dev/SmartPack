"""Reusable gRPC client. Callers handle grpc.RpcError using code()/details()."""

import grpc

import packing_pb2 as pb
import packing_pb2_grpc as rpc


class PackingClient:
    def __init__(self, target='127.0.0.1:50051', timeout=5.0, stream_timeout=60.0):
        self.timeout = timeout
        self.stream_timeout = stream_timeout
        self.channel = grpc.insecure_channel(target)
        self.stub = rpc.PackingServiceStub(self.channel)

    def get_categories(self):
        return self.stub.GetCategories(pb.EmptyRequest(), timeout=self.timeout)

    def get_items_by_category(self, category):
        return self.stub.GetItemsByCategory(pb.CategoryRequest(category=category), timeout=self.timeout)

    def search_items(self, query):
        return self.stub.SearchItems(pb.SearchRequest(query=query), timeout=self.timeout)

    def stream_packing_items(self, categories):
        # Return the real response iterator, retaining its cancel() method.
        return self.stub.StreamPackingItems(pb.StreamItemsRequest(categories=categories), timeout=self.stream_timeout)

    def close(self):
        self.channel.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
